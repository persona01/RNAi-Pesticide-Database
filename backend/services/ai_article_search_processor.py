import hashlib
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import AI_ARTICLE_SEARCH_MAX_PAGES, AI_READER_ELIGIBILITY_MODE
from services.ai_reader_pipeline.windowing import (
    build_budgeted_windows,
    prepare_extraction_pages,
)
from services.ai_article_search_llm import DeepSeekV4FlashLLM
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

    def _run_llm_json(self, messages, request_label, slow_request_callback=None, clear_warning_callback=None, model=None):
        request_done = threading.Event()

        def watchdog():
            if request_done.wait(timeout=90):
                return
            self._watchdog_call(slow_request_callback, request_label)

        watchdog_thread = None
        if slow_request_callback:
            watchdog_thread = threading.Thread(target=watchdog, daemon=True)
            watchdog_thread.start()

        try:
            return self.llm.chat_json(messages, model=model)
        finally:
            request_done.set()
            self._clear_warning(clear_warning_callback)
            if watchdog_thread:
                watchdog_thread.join(timeout=0.1)

    def extract_records(
        self,
        categories,
        chunk_text: str,
        request_label: str = "extraction",
        slow_request_callback=None,
        clear_warning_callback=None,
        recovery_mode: bool = False,
    ) -> List[Dict[str, Any]]:
        if isinstance(categories, str):
            normalized_categories = normalize_categories([categories])
        else:
            normalized_categories = normalize_categories(categories)
        normalized_categories = normalized_categories or ["others"]
        extraction_prompt = build_extraction_prompt(REGISTRY, normalized_categories)
        del recovery_mode
        messages = [
            {"role": "system", "content": extraction_prompt},
            {"role": "user", "content": chunk_text},
        ]
        result = self._run_llm_json(
            messages,
            request_label=request_label,
            slow_request_callback=slow_request_callback,
            clear_warning_callback=clear_warning_callback,
        )
        initial_response_shape = self._extraction_response_shape(result)
        repair_attempted = False
        try:
            status, raw_records, reason = self._validate_extraction_envelope(result)
        except ValueError as initial_error:
            repair_attempted = True
            repair_messages = [
                {
                    "role": "system",
                    "content": (
                        extraction_prompt
                        + "\nThe previous response failed schema validation. Repair it to the exact JSON envelope "
                        "{status, records, reason}. Preserve supported candidate content; do not "
                        "add scientific facts or restore excluded experiments or fields. "
                        "status is success or no_evidence. Return JSON only."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Validation error: {initial_error}\n"
                        f"Invalid response: {json.dumps(result, ensure_ascii=False)}"
                    ),
                },
            ]
            result = self._run_llm_json(
                repair_messages,
                request_label=f"{request_label}:schema-repair",
                slow_request_callback=slow_request_callback,
                clear_warning_callback=clear_warning_callback,
            )
            try:
                status, raw_records, reason = self._validate_extraction_envelope(result)
            except ValueError as repair_error:
                diagnostic = {
                    "response_shape": self._extraction_response_shape(result),
                    "initial_response_shape": initial_response_shape,
                    "repair_attempted": True,
                    "status": "schema_invalid",
                    "candidate_count": 0,
                    "schema_error": str(repair_error),
                }
                self._last_extraction_diagnostic = diagnostic
                raise ExtractionSchemaError(str(repair_error), diagnostic) from repair_error

        response_shape = self._extraction_response_shape(result)
        diagnostic: Dict[str, Any] = {
            "response_shape": response_shape,
            "initial_response_shape": initial_response_shape,
            "repair_attempted": repair_attempted,
            "status": status,
            "candidate_count": 0,
            "schema_error": None,
        }

        records: List[Dict[str, Any]] = []
        for record in raw_records:
            category = str(record.get("category") or "").lower()
            if category not in normalized_categories:
                category = normalized_categories[0] if len(normalized_categories) == 1 else "uncertain"
            copied = dict(record)
            copied["category"] = category
            records.append(copied)
        diagnostic.update({
            "candidate_count": len(records),
            "reason": str(reason or ""),
        })
        self._last_extraction_diagnostic = diagnostic
        return records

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
        unexpected_keys = sorted(set(result).difference(required_keys))
        if unexpected_keys:
            fail("Extraction response has unexpected top-level keys: " + ", ".join(unexpected_keys))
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

    def _consume_extraction_diagnostic(
        self,
        records: List[Dict[str, Any]],
        *,
        request_label: str,
        source_pages: List[Any],
    ) -> Dict[str, Any]:
        diagnostic = getattr(self, "_last_extraction_diagnostic", None)
        if not isinstance(diagnostic, dict):
            diagnostic = {
                "response_shape": "unavailable",
                "status": "success" if records else "no_evidence",
                "candidate_count": len(records),
                "schema_error": None,
                "reason": "diagnostic unavailable for overridden extractor",
            }
        result = dict(diagnostic)
        result["request_label"] = request_label
        result["source_pages"] = list(source_pages)
        return result

    def run_pdf(
        self,
        file_path: str,
        progress_callback=None,
        cancel_callback=None,
        stage_callback=None,
        slow_request_callback=None,
        clear_warning_callback=None,
        document_sha256: Optional[str] = None,
    ) -> AIReaderProcessOutput:
        def check_cancel():
            if cancel_callback and cancel_callback():
                raise TaskCancelledError("Task cancelled by user.")

        check_cancel()
        document_sha256 = str(document_sha256 or _file_sha256(file_path)).strip().lower()
        document_id = f"sha256:{document_sha256}" if document_sha256 else f"source:{Path(file_path).name}"
        if stage_callback:
            stage_callback("parsing", 10)
        pages = self.parser.parse_pdf(
            file_path,
            progress_callback=progress_callback,
            max_pages=AI_ARTICLE_SEARCH_MAX_PAGES,
        )
        if not pages:
            raise ValueError("No pages were extracted from the PDF.")

        text_pages = [page for page in pages if (page.get("content") or "").strip()]
        if not text_pages:
            raise ValueError("No readable text could be extracted from the PDF.")
        extraction_pages, exclusions = prepare_extraction_pages(text_pages)
        windows = build_budgeted_windows(extraction_pages)
        categories = list(VALID_CATEGORIES)

        if stage_callback:
            stage_callback("extracting", 35)

        raw_extracted_records: List[Dict[str, Any]] = []
        candidate_batches: List[Dict[str, Any]] = []
        extraction_window_diagnostics: List[Dict[str, Any]] = []
        total_windows = len(windows)
        for index, window in enumerate(windows, start=1):
            check_cancel()
            if stage_callback:
                progress = 35 + int((index - 1) / max(total_windows, 1) * 50)
                stage_callback(f"extracting window {index}/{total_windows}", min(progress, 85))

            request_label = f"AI_article_search:extract:{index}/{total_windows}"
            self._last_extraction_diagnostic = None
            window_records = self.extract_records(
                categories,
                str(window.get("text") or ""),
                request_label=request_label,
                slow_request_callback=slow_request_callback,
                clear_warning_callback=clear_warning_callback,
            )
            diagnostic = self._consume_extraction_diagnostic(
                window_records,
                request_label=request_label,
                source_pages=list(window.get("page_numbers") or []),
            )
            diagnostic.update({
                "estimated_tokens": int(window.get("estimated_tokens") or 0),
                "source_spans": list(window.get("source_spans") or []),
                "overlap_source_spans": list(window.get("overlap_source_spans") or []),
            })
            extraction_window_diagnostics.append(diagnostic)
            window_candidates: List[Dict[str, Any]] = []
            for record_index, record in enumerate(window_records, start=1):
                if not isinstance(record, dict):
                    continue
                copied_record = dict(record)
                raw_extracted_records.append(copied_record)
                window_candidates.append(
                    {
                        "candidate_id": f"w{index:03d}-r{record_index:03d}",
                        "window_index": index,
                        "source_pages": list(window.get("page_numbers") or []),
                        "record": copied_record,
                    }
                )
            candidate_batches.append(
                {
                    "window_index": index,
                    "window_text": str(window.get("text") or ""),
                    "source_pages": list(window.get("page_numbers") or []),
                    "candidates": window_candidates,
                }
            )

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

