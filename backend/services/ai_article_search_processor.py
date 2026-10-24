import hashlib
import json
import threading
import time
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import AI_ARTICLE_SEARCH_MAX_PAGES, AI_READER_ELIGIBILITY_MODE
from services.ai_reader_pipeline.windowing import (
    build_budgeted_windows,
    prepare_extraction_pages,
)
from services.ai_article_search_llm import DeepSeekV4FlashLLM, ReaderRequestCancelled
from services.ai_article_search_pdf import AIArticleSearchPdfParser
from services.ai_article_search_prompt import (
    PROMPT_VERSION,
    VALID_CATEGORIES,
    build_extraction_prompt,
    normalize_categories,
)
from services.ai_reader_pipeline.contract import (
    CURATION_POLICY_VERSION,
    PIPELINE_VERSION,
    SCHEMA_VERSION,
    build_contract,
)
from services.ai_reader_pipeline.eligibility_judge import judge_candidates
from services.ai_reader_pipeline.cpr import migrate_to_cpr_v2, merge_extracted_context
from services.ai_reader_pipeline.presentation import build_public_result


def _load_registry():
    import os

    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "schema_registry.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"base_fields": {}, "specific_fields": {}}


REGISTRY = _load_registry()


def _file_sha256(file_path: str) -> str:
    path = Path(file_path)
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class TaskCancelledError(Exception):
    pass


class ExtractionSchemaError(ValueError):
    """The model returned JSON that does not satisfy the extraction envelope."""

    def __init__(self, message: str, diagnostic: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.diagnostic = dict(diagnostic or {})


@dataclass(frozen=True)
class AIReaderProcessOutput:
    public_result: Dict[str, Any]
    internal_result: Dict[str, Any]


class AIArticleSearchProcessor:
    """Independent AI_article_search extraction pipeline."""

    def __init__(self):
        self.parser = AIArticleSearchPdfParser()
        self.llm = DeepSeekV4FlashLLM()
        self.eligibility_mode = AI_READER_ELIGIBILITY_MODE

    def _get_eligibility_mode(self) -> str:
        mode = str(
            getattr(self, "eligibility_mode", AI_READER_ELIGIBILITY_MODE)
        ).strip().lower()
        if mode not in {"frozen", "judge"}:
            raise ValueError(
                "AI_READER_ELIGIBILITY_MODE must be 'frozen' or 'judge'."
            )
        return mode

    def _watchdog_call(self, callback, request_label):
        if callback:
            try:
                callback(request_label)
            except Exception:
                pass

    def _clear_warning(self, callback):
        if callback:
            try:
                callback()
            except Exception:
                pass

    def _run_llm_json(self, messages, request_label, slow_request_callback=None,
                      clear_warning_callback=None, model=None, cancel_callback=None, metric_callback=None):
        request_done = threading.Event()
        def watchdog():
            if not request_done.wait(timeout=90):
                self._watchdog_call(slow_request_callback, request_label)
        if slow_request_callback:
            threading.Thread(target=watchdog, daemon=True).start()
        try:
            return self.llm.chat_json(messages, model=model, cancel_callback=cancel_callback,
                                      metric_callback=metric_callback)
        except ReaderRequestCancelled as exc:
            raise TaskCancelledError(str(exc)) from exc
        finally:
            request_done.set()
            self._clear_warning(clear_warning_callback)

    def extract_window(self, categories, chunk_text, request_label="extraction",
                       slow_request_callback=None, clear_warning_callback=None,
                       cancel_callback=None, include_publication=True, diagnostic=None):
        categories = normalize_categories([categories] if isinstance(categories, str) else categories) or ["others"]
        prompt = build_extraction_prompt(REGISTRY, categories)
        prompt += ("\nExtract publication metadata from the supplied opening text." if include_publication
                   else "\nDo not output publication; opening-window metadata is handled separately.")
        metrics = diagnostic if diagnostic is not None else {}
        result = self._run_llm_json([
            {"role": "system", "content": prompt}, {"role": "user", "content": chunk_text}],
            request_label, slow_request_callback, clear_warning_callback,
            cancel_callback=cancel_callback, metric_callback=metrics.update)
        # Metadata requested for removal is never published if the model still emits it.
        omitted = sorted(set(result) - {"status", "records", "reason", "publication", "experiments", "arms", "measurements", "report_data"}) if isinstance(result, dict) else []
        if isinstance(result, dict):
            result = {k: v for k, v in result.items() if k not in omitted}
            result.setdefault("reason", None)
        invalid_context = []
        if isinstance(result, dict):
            for key in ("publication", "experiments", "arms", "measurements"):
                if key not in result:
                    continue
                value = result[key]
                if key == "publication":
                    if not isinstance(value, dict):
                        invalid_context.append(key)
                        result.pop(key)
                        continue
                    objects = [value]
                else:
                    if not isinstance(value, list):
                        invalid_context.append(key)
                        result.pop(key)
                        continue
                    objects = []
                    for index, item in enumerate(value):
                        if isinstance(item, dict):
                            objects.append(item)
                        else:
                            invalid_context.append(f"{key}[{index}]")
                    result[key] = objects
                for item in objects:
                    for name in ("source_ids", "page", "quote", "unit", "timepoint", "conditions"):
                        item.pop(name, None)
                    for name in ("source_id", "experiment_id", "arm_id", "control_arm_id", "logical_field", "description", "text", "kind", "role"):
                        if name in item and item[name] is not None and not isinstance(item[name], str):
                            invalid_context.append(f"{key}.{name}")
                            item.pop(name)
        report_data_value = result.pop('report_data', None) if isinstance(result, dict) else None
        status, records, reason = self._validate_extraction_envelope(result)
        from services.workbench.paper_analysis import PaperReportData
        report_data = None
        if isinstance(report_data_value, dict):
            try:
                report_data = PaperReportData.model_validate(report_data_value).model_dump(mode="json")
            except ValueError:
                invalid_context.append("report_data")
        context = {key: result[key] for key in ("publication", "experiments", "arms", "measurements") if key in result}
        for record in records:
            category = str(record.get("category") or "").lower()
            record["category"] = category if category in categories else "uncertain"
            if isinstance(record.get("owner_binding"), dict):
                record["owner_binding"].pop("source_quote", None)
        for key in ("publication", "experiments", "arms", "measurements"):
            objects = [context[key]] if key == "publication" and key in context else context.get(key, [])
            for item in objects:
                for name in ("source_ids", "page", "quote", "unit", "timepoint", "conditions"):
                    item.pop(name, None)
        context["_document_only"] = True
        return {"status": "done", "records": records, "cpr": context, "report_data": report_data,
                "diagnostic": {**{k:v for k,v in metrics.items() if k != "raw_response"},
                    "response_shape": self._extraction_response_shape(result), "status": status,
                    "candidate_count": len(records), "reason": reason, "repair_attempted": False,
                    "omitted_output_keys": omitted, "invalid_context_fields": invalid_context},
                "raw_response": metrics.get("raw_response", "")}

    def extract_records(self, categories, chunk_text, request_label="extraction",
                        slow_request_callback=None, clear_warning_callback=None, recovery_mode=False):
        return self.extract_window(categories, chunk_text, request_label,
                                   slow_request_callback, clear_warning_callback)["records"]

    @staticmethod
    def _validate_extraction_envelope(result: Any) -> tuple[str, List[Dict[str, Any]], Any]:
        def fail(message: str):
            raise ValueError(message)

        if not isinstance(result, dict):
            fail("Extraction response must be a top-level object, not an array or scalar.")
        required_keys = {"status", "records", "reason"}
        missing_keys = sorted(required_keys.difference(result))
        if missing_keys:
            fail("Extraction response is missing required keys: " + ", ".join(missing_keys))
        context_keys = {"publication", "experiments", "arms", "measurements", "author_claims", "source_locators", "unresolved_items"}
        unexpected_keys = sorted(set(result).difference(required_keys | context_keys))
        if unexpected_keys:
            fail("Extraction response has unexpected top-level keys: " + ", ".join(unexpected_keys))
        for key in context_keys.intersection(result):
            value = result[key]
            if key == "publication":
                if not isinstance(value, dict):
                    fail("publication must be an object")
            elif not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
                fail(f"{key} must be an array of objects")
            objects = [value] if key == "publication" else value
            for item in objects:
                if "source_ids" in item and (not isinstance(item["source_ids"], list)
                        or any(not isinstance(label, str) for label in item["source_ids"])):
                    fail(f"{key}.source_ids must be an array of strings")
                for name in ("source_id", "experiment_id", "arm_id", "control_arm_id", "logical_field", "quote", "unit", "section", "figure_or_table", "description", "text", "kind", "role"):
                    if name in item and item[name] is not None and not isinstance(item[name], str):
                        fail(f"{key}.{name} must be a string or null")
                if "timepoint" in item and item["timepoint"] is not None and (
                        isinstance(item["timepoint"], bool) or not isinstance(item["timepoint"], (str, int, float))):
                    fail(f"{key}.timepoint must be text or a number")
        status = result.get("status")
        if status not in {"success", "no_evidence"}:
            fail("Extraction status must be 'success' or 'no_evidence'.")
        raw_records = result.get("records")
        if not isinstance(raw_records, list):
            fail("Extraction records must be an array.")
        reason = result.get("reason")
        if reason is not None and not isinstance(reason, str):
            fail("Extraction reason must be a string or null.")
        if status == "no_evidence":
            if raw_records:
                fail("A no_evidence response must contain an empty records array.")
            if not str(reason or "").strip():
                fail("A no_evidence response requires a non-empty reason.")
        elif not raw_records:
            fail("An empty extraction must use status 'no_evidence', not 'success'.")

        records: List[Dict[str, Any]] = []
        for index, record in enumerate(raw_records):
            if not isinstance(record, dict):
                fail(f"Extraction record at index {index} must be an object.")
            records.append(record)
        return status, records, reason

    @staticmethod
    def _extraction_response_shape(result: Any) -> str:
        if isinstance(result, dict):
            keys = ",".join(sorted(str(key) for key in result))
            return f"object:{keys}"
        if isinstance(result, list):
            return "array"
        if result is None:
            return "null"
        return type(result).__name__

    def run_pdf(
        self,
        file_path: str,
        progress_callback=None,
        cancel_callback=None,
        stage_callback=None,
        slow_request_callback=None,
        clear_warning_callback=None,
        document_sha256: Optional[str] = None,
        load_window_callback=None,
        save_window_callback=None,
        completed_windows_only=False,
    ) -> AIReaderProcessOutput:
        def check_cancel():
            if cancel_callback and cancel_callback():
                raise TaskCancelledError("Task cancelled by user.")

        run_started = time.perf_counter()
        check_cancel()
        document_sha256 = str(document_sha256 or _file_sha256(file_path)).strip().lower()
        document_id = f"sha256:{document_sha256}" if document_sha256 else f"source:{Path(file_path).name}"
        if stage_callback:
            stage_callback("parsing", 10)
        pages = self.parser.parse_pdf(
            file_path,
            progress_callback=progress_callback,
            max_pages=AI_ARTICLE_SEARCH_MAX_PAGES,
            cancel_callback=check_cancel,
        )
        if not pages:
            raise ValueError("No pages were extracted from the PDF.")

        text_pages = [page for page in pages if (page.get("content") or "").strip()]
        if not text_pages:
            raise ValueError("No readable text could be extracted from the PDF.")
        parsing_ms = round((time.perf_counter() - run_started) * 1000, 2)
        splitting_started = time.perf_counter()
        extraction_pages, exclusions = prepare_extraction_pages(text_pages)
        windows = build_budgeted_windows(extraction_pages)
        splitting_ms = round((time.perf_counter() - splitting_started) * 1000, 2)
        categories = list(VALID_CATEGORIES)

        if stage_callback:
            stage_callback("extracting", 35)

        raw_extracted_records: List[Dict[str, Any]] = []
        candidate_batches: List[Dict[str, Any]] = []
        extraction_window_diagnostics: List[Dict[str, Any]] = []
        total_windows = len(windows)
        extraction_started = time.perf_counter()
        abort = threading.Event()
        def cancelled():
            return abort.is_set() or bool(cancel_callback and cancel_callback())
        def extract_one(index, window):
            text = str(window.get("text") or "")
            signature = hashlib.sha256(json.dumps({
                "document": document_sha256, "text": text, "index": index,
                "prompt": PROMPT_VERSION, "pipeline": PIPELINE_VERSION,
                "policy": CURATION_POLICY_VERSION, "model": self.llm.model,
                "thinking_mode": getattr(self.llm, "thinking_mode", "provider_default"),
                "eligibility": self._get_eligibility_mode(), "format": "compact-window-v1",
            }, sort_keys=True).encode()).hexdigest()
            cached = load_window_callback(index, signature) if load_window_callback else None
            if cached:
                cached = dict(cached)
                cached["diagnostic"] = {**cached["diagnostic"], "reused": True}
                return index, window, cached
            if completed_windows_only:
                raise ValueError(f"Window {index} has no saved successful result")
            metric = {}
            try:
                if cancelled():
                    raise TaskCancelledError("Task cancelled by user.")
                payload = self.extract_window(categories, text,
                    request_label=f"AI_article_search:extract:{index}/{total_windows}",
                    slow_request_callback=slow_request_callback,
                    clear_warning_callback=clear_warning_callback,
                    cancel_callback=cancelled, include_publication=index == 1, diagnostic=metric)
                if save_window_callback:
                    save_window_callback(index, signature, payload)
                return index, window, payload
            except Exception as exc:
                if save_window_callback:
                    save_window_callback(index, signature, {"status": "failed", "metric": metric,
                        "error_type": type(exc).__name__, "error": str(exc)})
                raise

        results, errors = [], []
        concurrency = max(1, min(2, int(os.getenv("AI_READER_WINDOW_CONCURRENCY", "2"))))
        if stage_callback:
            stage_callback(f"extracting 0/{total_windows} ({concurrency} parallel)", 35)
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            pending = {pool.submit(extract_one, index, window): index
                       for index, window in enumerate(windows, 1)}
            for future in as_completed(pending):
                try:
                    results.append(future.result())
                    if stage_callback:
                        stage_callback(f"extracted {len(results)}/{total_windows}",
                                       35 + int(len(results) / max(total_windows, 1) * 50))
                except Exception as exc:
                    errors.append((pending[future], exc))
                    # Preserve other successful in-flight windows. Cancel all only on user cancellation.
                    if isinstance(exc, TaskCancelledError):
                        abort.set()
        # User cancellation still wins. An ordinary window failure does not
        # discard valid, independently extracted records from other windows.
        for _, error in errors:
            if isinstance(error, TaskCancelledError):
                raise error
        if errors and not results:
            raise errors[0][1]
        check_cancel()
        for index, window, payload in sorted(results, key=lambda item: item[0]):
            window_records = payload["records"]
            extraction_window_diagnostics.append({**payload["diagnostic"], "window_index": index,
                "estimated_tokens": int(window.get("estimated_tokens") or 0)})
            candidates = [{"candidate_id": f"w{index:03d}-r{n:03d}", "window_index": index,
                           "source_pages": [], "record": dict(record)}
                          for n, record in enumerate(window_records, 1)]
            raw_extracted_records.extend(dict(record) for record in window_records)
            candidate_batches.append({"window_index": index, "window_text": str(window.get("text") or ""),
                "source_pages": [], "candidates": candidates, "cpr": payload["cpr"]})
        extraction_ms = round((time.perf_counter() - extraction_started) * 1000, 2)

        judge_accepted: List[Dict[str, Any]] = []
        judge_rejected: List[Dict[str, Any]] = []
        judge_uncertain: List[Dict[str, Any]] = []
        judge_windows: List[Dict[str, Any]] = []
        nonempty_batches = [
            batch for batch in candidate_batches if batch["candidates"]
        ]
        eligibility_mode = self._get_eligibility_mode()
        if eligibility_mode == "judge":
            for judge_index, batch in enumerate(nonempty_batches, start=1):
                check_cancel()
                if stage_callback:
                    judge_progress = 85 + int(
                        (judge_index - 1) / max(len(nonempty_batches), 1) * 10
                    )
                    stage_callback(
                        f"judging eligibility {judge_index}/{len(nonempty_batches)}",
                        min(judge_progress, 94),
                    )
                request_label = (
                    "AI_article_search:eligibility:"
                    f"{judge_index}/{len(nonempty_batches)}"
                )
                result = judge_candidates(
                    window_text=batch["window_text"],
                    source_pages=batch["source_pages"],
                    candidates=batch["candidates"],
                    llm_call=lambda messages, label=request_label: self._run_llm_json(
                        messages,
                        request_label=label,
                        slow_request_callback=slow_request_callback,
                        clear_warning_callback=clear_warning_callback,
                    ),
                )
                judge_accepted.extend(result.accepted)
                judge_rejected.extend(result.rejected)
                judge_uncertain.extend(result.uncertain)
                judge_windows.append(
                    {
                        "window_index": batch["window_index"],
                        "candidate_count": len(batch["candidates"]),
                        "accepted_count": len(result.accepted),
                        "rejected_count": len(result.rejected),
                        "uncertain_count": len(result.uncertain),
                        "repair_attempted": result.repair_attempted,
                        "decisions": result.decisions,
                    }
                )
                check_cancel()

            publishable_candidate_ids = {
                str(candidate.get("candidate_id") or "")
                for candidate in [*judge_accepted, *judge_uncertain]
            }
            publishable_candidates = [
                candidate
                for batch in nonempty_batches
                for candidate in batch["candidates"]
                if str(candidate.get("candidate_id") or "")
                in publishable_candidate_ids
            ]
        else:
            publishable_candidates = [
                candidate
                for batch in nonempty_batches
                for candidate in batch["candidates"]
            ]

        eligible_records = [
            dict(candidate.get("record") or {})
            for candidate in publishable_candidates
        ]
        eligible_candidate_ids = [
            str(candidate.get("candidate_id") or "")
            for candidate in publishable_candidates
        ]
        eligibility_diagnostic = {
            "mode": eligibility_mode,
            "input_count": len(raw_extracted_records),
            "accepted_count": len(judge_accepted),
            "rejected_count": len(judge_rejected),
            "uncertain_count": len(judge_uncertain),
            "published_without_judge_count": (
                len(publishable_candidates)
                if eligibility_mode == "frozen"
                else 0
            ),
            "rejected": judge_rejected,
            "uncertain": judge_uncertain,
            "windows": judge_windows,
        }

        contract = build_contract(
            eligible_records,
            field_registry=REGISTRY,
            candidate_contexts=[
                {
                    "candidate_id": candidate.get("candidate_id"),
                    "source_pages": candidate.get("source_pages") or [],
                    "source_window": next(
                        (
                            batch.get("window_text") or ""
                            for batch in nonempty_batches
                            if batch.get("window_index")
                            == candidate.get("window_index")
                        ),
                        "",
                    ),
                }
                for candidate in publishable_candidates
            ],
        )
        projections = contract.projections
        field_rejections = []
        for rejection in contract.field_rejections:
            copied_rejection = dict(rejection)
            record_index = copied_rejection.get("record_index")
            if (
                isinstance(record_index, int)
                and 0 <= record_index < len(eligible_candidate_ids)
            ):
                copied_rejection["candidate_id"] = eligible_candidate_ids[record_index]
            field_rejections.append(copied_rejection)
        record_rejections = []
        for rejection in contract.variant_rejections:
            copied_rejection = dict(rejection)
            record_index = copied_rejection.get("record_index")
            if (
                isinstance(record_index, int)
                and 0 <= record_index < len(eligible_candidate_ids)
            ):
                copied_rejection["candidate_id"] = eligible_candidate_ids[record_index]
            record_rejections.append(copied_rejection)
        internal_result: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "pipeline_version": PIPELINE_VERSION,
            "prompt_version": PROMPT_VERSION,
            "policy_version": CURATION_POLICY_VERSION,
            "document_id": document_id,
            "entries": contract.entries,
            "evidence_variants": contract.evidence_variants,
            "quarantined_candidates": record_rejections,
            "gate_decisions": contract.gate_decisions,
            "db_projections": projections,
        }
        window_candidate_count = sum(item["candidate_count"] for item in extraction_window_diagnostics)
        internal_result["diagnostics"] = {
            "extraction": {
                "extraction_strategy": "full-coverage-token-windows-v1",
                "windows": extraction_window_diagnostics,
                "failed_windows": [{"window_index": index, "error_type": type(error).__name__,
                                    "error": str(error)} for index, error in errors],
                "excluded_sections": exclusions,
                "recovery": None,
                "recovery_attempted": False,
                "window_candidate_count": window_candidate_count,
                "total_candidate_count": window_candidate_count,
                "eligibility": eligibility_diagnostic,
                "fields": {
                    "rejected_count": len(field_rejections),
                    "rejections": field_rejections,
                },
                "records": {
                    "quarantined_count": len(record_rejections),
                    "quarantined": record_rejections,
                },
                "gate": {
                    "hard_count": sum(
                        item.get("level") == "hard"
                        for item in contract.gate_decisions
                    ),
                    "soft_count": sum(
                        item.get("level") == "soft"
                        for item in contract.gate_decisions
                    ),
                    "allow_count": sum(
                        item.get("level") == "allow"
                        for item in contract.gate_decisions
                    ),
                    "decisions": contract.gate_decisions,
                },
                "terminal_reason": (
                    "success"
                    if projections
                    else (
                        "records_quarantined_missing_required_target_gene"
                        if record_rejections
                        else "llm_no_database_records"
                    )
                ),
                "stage_counts": {
                    "entries": len(contract.entries),
                    "evidence_variants": len(contract.evidence_variants),
                    "projections": len(projections),
                    "quarantined_records": len(record_rejections),
                },
            }
        }

        if stage_callback:
            stage_callback("finalizing", 95)

        extracted_categories = list(dict.fromkeys(
            str(item.get("category") or "")
            for item in projections
            if str(item.get("category") or "")
        ))
        if not extracted_categories and record_rejections:
            extracted_categories = list(dict.fromkeys(
                str(item.get("category") or "")
                for item in record_rejections
                if str(item.get("category") or "")
            ))
        internal_result["diagnostics"]["timings"] = {"parsing_ms": parsing_ms, "splitting_ms": splitting_ms,
                                                   "extraction_ms": extraction_ms, "parallelism": concurrency}
        internal_result = migrate_to_cpr_v2(internal_result)
        internal_result = merge_extracted_context(internal_result, candidate_batches)
        context_failures = [item for item in extraction_window_diagnostics if item.get("invalid_context_fields")]
        if context_failures:
            internal_result["diagnostics"]["extraction"]["context_incomplete"] = True
        public_result = build_public_result(
            internal_result,
            classification={
                "is_relevant": bool(projections or record_rejections),
                "categories": extracted_categories,
                "primary_category": extracted_categories[0] if extracted_categories else "irrelevant",
                "reasoning": (
                    "Database records extracted from the covered article body."
                    if projections
                    else (
                        "Candidate records were found but quarantined because required Target Gene was missing or invalid."
                        if record_rejections
                        else "No supported database record was found in the covered article body."
                    )
                ),
            },
            document={"source_file": Path(file_path).name, "sha256": document_sha256},
        )
        internal_result["diagnostics"]["timings"]["processor_ms"] = round((time.perf_counter() - run_started) * 1000, 2)
        return AIReaderProcessOutput(public_result=public_result, internal_result=internal_result)

    def process_pdf(
        self,
        file_path: str,
        progress_callback=None,
        cancel_callback=None,
        stage_callback=None,
        slow_request_callback=None,
        clear_warning_callback=None,
        include_diagnostics: bool = False,
    ) -> Dict[str, Any]:
        """Return the sole public result; diagnostics remain server-side."""
        del include_diagnostics
        return self.run_pdf(
            file_path,
            progress_callback=progress_callback,
            cancel_callback=cancel_callback,
            stage_callback=stage_callback,
            slow_request_callback=slow_request_callback,
            clear_warning_callback=clear_warning_callback,
        ).public_result

