import json
import threading
from typing import Any, Dict, List, Optional

from config import DOWNSTREAM_REFERENCE_MAX_PAGES
from services.downstream_reference_aggregator import (
    build_page_chunks,
    merge_extracted_records,
    render_chunk_text,
)
from services.downstream_reference_database import normalize_extracted_record
from services.downstream_reference_llm import DeepSeekV4FlashLLM
from services.downstream_reference_pdf import DownstreamReferencePdfParser


def _load_registry():
    import os

    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "schema_registry.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"base_fields": {}, "specific_fields": {}}


REGISTRY = _load_registry()


class TaskCancelledError(Exception):
    pass


class DownstreamReferenceProcessor:
    """Independent downstream reference extraction pipeline."""

    def __init__(self):
        self.parser = DownstreamReferencePdfParser()
        self.llm = DeepSeekV4FlashLLM()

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

    def classify(
        self,
        document_text: str,
        request_label: str = "classification",
        slow_request_callback=None,
        clear_warning_callback=None,
    ) -> Dict[str, Any]:
        base_fields = REGISTRY.get("base_fields", {})
        category_fields = REGISTRY.get("specific_fields", {})

        field_lines = []
        for field_name, info in base_fields.items():
            field_lines.append(f"- {field_name}: {info.get('db_column', field_name)}")
        for category, fields in category_fields.items():
            for field_name, info in fields.items():
                field_lines.append(f"- {category}.{field_name}: {info.get('db_column', field_name)}")

        prompt = (
            "You are an RNAi research classifier for plant RNA pesticide papers.\n"
            "Decide whether the document is relevant to SIGS, HIGS, MIGS, VIGS, or OTHER RNAi pesticide work.\n"
            "Return JSON with keys: is_relevant (boolean), category (one of sigs/higs/migs/vigs/others), reasoning (short string).\n"
            "Use 'others' when the paper is related but does not fit a narrower category.\n"
            "Available extraction fields include:\n"
            + "\n".join(field_lines)
        )

        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": document_text[:30000]},
        ]
        result = self._run_llm_json(
            messages,
            request_label=request_label,
            slow_request_callback=slow_request_callback,
            clear_warning_callback=clear_warning_callback,
        )
        is_relevant = bool(result.get("is_relevant", True))
        category = str(result.get("category") or "others").lower()
        if category not in {"sigs", "higs", "migs", "vigs", "others"}:
            category = "others"

        return {
            "is_relevant": is_relevant,
            "category": category,
            "reasoning": str(result.get("reasoning") or ""),
        }

    def extract_records(
        self,
        category: str,
        chunk_text: str,
        request_label: str = "extraction",
        slow_request_callback=None,
        clear_warning_callback=None,
    ) -> List[Dict[str, Any]]:
        category = (category or "others").lower()
        base_fields = REGISTRY.get("base_fields", {})
        category_fields = REGISTRY.get("specific_fields", {}).get(category, {})
        all_fields = {**base_fields, **category_fields}

        schema_lines = []
        for field_name, info in all_fields.items():
            schema_lines.append(f"- {field_name}: {info.get('db_column', field_name)}")

        prompt = (
            "You are extracting structured records from a plant RNAi paper chunk.\n"
            f"Target category: {category}.\n"
            "Return JSON with key 'records' containing a list of objects.\n"
            "Each record should use these snake_case keys when evidence exists, otherwise null:\n"
            + "\n".join(schema_lines)
            + "\nOnly include fields from this category and common RNAi fields. Do not invent values."
        )

        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": chunk_text[:30000]},
        ]
        result = self._run_llm_json(
            messages,
            request_label=request_label,
            slow_request_callback=slow_request_callback,
            clear_warning_callback=clear_warning_callback,
        )
        records = result.get("records") or []
        normalized_records = []
        for record in records:
            if not isinstance(record, dict):
                continue
            normalized_records.append(record)
        return normalized_records

    def process_pdf(
        self,
        file_path: str,
        progress_callback=None,
        cancel_callback=None,
        stage_callback=None,
        slow_request_callback=None,
        clear_warning_callback=None,
    ) -> Dict[str, Any]:
        def check_cancel():
            if cancel_callback and cancel_callback():
                raise TaskCancelledError("Task cancelled by user.")

        check_cancel()
        if stage_callback:
            stage_callback("parsing", 10)
        pages = self.parser.parse_pdf(
            file_path,
            progress_callback=progress_callback,
            max_pages=DOWNSTREAM_REFERENCE_MAX_PAGES,
        )
        if not pages:
            raise ValueError("No pages were extracted from the PDF.")

        text_pages = [page for page in pages if (page.get("content") or "").strip()]
        if not text_pages:
            raise ValueError("No readable text could be extracted from the PDF.")

        if stage_callback:
            stage_callback("classifying", 40)
        classification_text = "\n\n".join(
            [f"--- Page {page['page_num']} ---\n{page.get('content') or ''}" for page in pages[:5]]
        )
        classification = self.classify(
            classification_text,
            request_label="downstream_reference:classify",
            slow_request_callback=slow_request_callback,
            clear_warning_callback=clear_warning_callback,
        )

        if not classification["is_relevant"]:
            return {
                "is_irrelevant": True,
                "category": "irrelevant",
                "classification_reasoning": classification["reasoning"],
                "records": [],
            }

        category = classification["category"]
        chunks = build_page_chunks(text_pages, chunk_size=4, overlap=1)
        if not chunks:
            chunks = [text_pages]

        extracted_chunks: List[Dict[str, Any]] = []
        total_chunks = len(chunks)
        for index, chunk_pages in enumerate(chunks, start=1):
            check_cancel()
            if stage_callback:
                progress = 40 + int((index - 1) / max(total_chunks, 1) * 40)
                stage_callback(f"extracting chunk {index}/{total_chunks}", min(progress, 85))

            chunk_text = render_chunk_text(chunk_pages)
            chunk_records = self.extract_records(
                category,
                chunk_text,
                request_label=f"downstream_reference:extract:{index}/{total_chunks}",
                slow_request_callback=slow_request_callback,
                clear_warning_callback=clear_warning_callback,
            )
            extracted_chunks.append({"records": chunk_records})

        records = merge_extracted_records(category, extracted_chunks)
        normalized_records = [normalize_extracted_record(category, record) for record in records]

        if stage_callback:
            stage_callback("finalizing", 95)

        return {
            "is_irrelevant": False,
            "category": category,
            "classification_reasoning": classification["reasoning"],
            "records": records,
            "normalized_records": normalized_records,
        }
