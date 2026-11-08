"""Entry point of the new extraction path.

``extract`` loads a PDF, asks the model for records in the documented shape,
validates every value against its claimed position, merges records that share an
identity, and returns one result object. It never writes to the database.
"""

from __future__ import annotations

import collections
import re
import time
from dataclasses import dataclass, field
from typing import Callable

from . import assemble as assemble_module
from . import model as model_module
from . import prompt as prompt_module
from . import validate as validate_module
from .document import Document, load_document

SCHEMA_VERSION = "paper-extraction-result-v1"

_DOI = re.compile(r"10\.\d{4,9}/[^\s,;)]+")
_BP_LENGTH = re.compile(r"\b\d{2,4}\s*[\u2013\u2014-]\s*\d{2,4}\s*bp\b", re.IGNORECASE)
_WEEKS_AFTER = re.compile(r"\bweeks?\s+after\b", re.IGNORECASE)


def document_checks(texts: dict[int, str], rows: list[dict]) -> list[dict]:
    """Flag fields the paper reports but the extraction left empty everywhere."""
    joined = " ".join(texts.values())
    issues = []

    def empty(column: str) -> bool:
        return not any(str((row.get("record") or {}).get(column) or "").strip() for row in rows)

    if _DOI.search(joined) and empty("Reference"):
        issues.append({"field": "reference", "reason": "reference_reported_but_empty"})
    if _BP_LENGTH.search(joined) and empty("RNA Length"):
        issues.append({"field": "rna_length", "reason": "length_reported_but_empty"})
    if _WEEKS_AFTER.search(joined) and empty("Notes"):
        issues.append({"field": "notes", "reason": "setup_interval_not_recorded"})
    return issues


@dataclass
class ExtractionOptions:
    max_pages: int | None = 30
    dpi: int = 150
    with_images: bool = True
    model: str | None = None
    timeout: float | None = None
    max_tokens: int | None = None
    extractor: Callable[[list[dict]], dict] | None = None


def page_texts(document: Document) -> dict[int, str]:
    return {page.number: page.text for page in document.body_pages}


def _payload_for(document: Document, opts: ExtractionOptions,
                 usage_out: dict, timing_out: dict) -> dict:
    """One model call over the document; on truncation split into two page ranges."""
    meta = {
        "first_page": min(p.number for p in document.body_pages),
        "last_page": max(p.number for p in document.body_pages),
    }
    messages = model_module.build_messages(
        document, prompt_module.system_prompt(), prompt_module.user_instruction(meta))
    if opts.extractor is not None:
        return opts.extractor(messages)
    try:
        reply = model_module.call_json(
            messages, model=opts.model, timeout=opts.timeout, max_tokens=opts.max_tokens)
    except model_module.ModelError as exc:
        pages = sorted(p.number for p in document.body_pages)
        if exc.kind != "truncated" or len(pages) < 2:
            raise
        middle = len(pages) // 2
        halves = [document.subset(pages[0], pages[middle - 1]),
                  document.subset(pages[middle], pages[-1])]
        merged = {"records": [], "unattached": []}
        for half in halves:
            part = _payload_for(half, opts, usage_out, timing_out)
            merged["records"].extend(part.get("records") or [])
            merged["unattached"].extend(part.get("unattached") or [])
        return merged
    usage_out.update(reply.usage or {})
    timing_out["model_elapsed_ms"] = timing_out.get("model_elapsed_ms", 0.0) + reply.elapsed_ms
    return reply.parsed


# Names inside a dosage entry: a gene symbol (letters and digits, e.g. SNF7), an
# RNase helper (dsdsRNase) or a carrier. Bare amounts are deliberately not matched.
DOSAGE_MARK = re.compile(
    r"[A-Za-z]+\d[A-Za-z0-9]*|\w*RNase\w*|\b(?:CQD|LDH|nanoparticle)\b", re.IGNORECASE)


def dosage_mixes_preparations(rows: list[dict]) -> list[int]:
    """Flag a dosage cell whose entries describe different preparations.

    Several amounts of one preparation ("200 ng/µl, 400 ng/µl") are legitimate.
    When one entry names dsSNF7 or a CQD carrier and another does not, the cell is
    holding two treatments that should be two records.
    """
    flagged = []
    for index, row in enumerate(rows):
        dosage = str((row.get("record") or {}).get("Dosage") or "")
        entries = [item.strip() for item in dosage.split(",") if item.strip()]
        if len(entries) < 2:
            continue
        marks = {frozenset(token.casefold() for token in DOSAGE_MARK.findall(entry))
                 for entry in entries}
        if len(marks) == 1:
            continue
        flagged.append(index)
        row.setdefault("issues", []).append({
            "field": "dosage", "reason": "dosage_mixes_preparations",
            "entries": entries[:4]})
    return flagged


def extract(pdf_path: str, options: ExtractionOptions | None = None) -> dict:
    opts = options or ExtractionOptions()
    started = time.perf_counter()
    document = load_document(pdf_path, max_pages=opts.max_pages, dpi=opts.dpi,
                             with_images=opts.with_images)
    texts = page_texts(document)
    if not texts:
        return _empty_result(pdf_path, document, "no_body_text", started)

    usage: dict = {}
    timing: dict = {}
    payload = _payload_for(document, opts, usage, timing)
    elapsed_ms = timing.get("model_elapsed_ms", 0.0)

    validation = validate_module.validate(payload, texts)
    assembly = assemble_module.assemble(validation.records)

    columns: list[str] = []
    for row in assembly.rows:
        for name in row["record"]:
            if name not in columns:
                columns.append(name)
    if any(row["mixed"] for row in assembly.rows) and "Mixed" not in columns:
        columns.append("Mixed")

    display_records = [
        {
            "record": row["record"],
            "mixed": row["mixed"],
            "positions": row["positions"],
            "outcomes": row["outcomes"],
            "issues": row["issues"],
            "members": row["members"],
        }
        for row in assembly.rows
    ]

    missing_fields = document_checks(texts, display_records)
    copied_rows = dosage_mixes_preparations(display_records)

    return {
        "schema_version": SCHEMA_VERSION,
        "prompt_version": prompt_module.PROMPT_VERSION,
        "document": {
            "path": pdf_path,
            "pages_parsed": len(document.pages),
            "body_page_numbers": sorted(texts),
            "cut_page": document.cut_page,
            "cut_reason": document.cut_reason,
            "kept_chars": document.kept_chars,
            "excluded_chars": document.excluded_chars,
            "figure_pages_after_cut": document.figure_pages_after_cut,
        },
        "display_columns": columns,
        "display_records": display_records,
        "records": validation.records,
        "unattached": validation.stats.get("unattached", []),
        "conflicts": assembly.conflicts,
        "document_issues": missing_fields,
        "summary": {
            "rows": len(display_records),
            "rows_with_mixed": assembly.stats["rows_with_mixed"],
            "mixed_entries": assembly.stats["mixed_entries"],
            "outcomes": assembly.stats["outcomes"],
            "unattached_entries": validation.stats.get("unattached_entries", 0),
            "records_rejected": validation.stats.get("records_rejected", 0),
            "issues": validation.stats.get("issues", 0),
            "conflicts": assembly.stats["conflicts"],
            "document_issues": len(missing_fields),
            "dosage_mixed_rows": len(copied_rows),
        },
        "diagnostics": {
            "usage": usage,
            "model_elapsed_ms": elapsed_ms,
            "total_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "validation": validation.stats,
            "assembly": assembly.stats,
        },
    }


def _empty_result(pdf_path: str, document: Document, reason: str, started: float) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "prompt_version": prompt_module.PROMPT_VERSION,
        "document": {
            "path": pdf_path,
            "pages_parsed": len(document.pages),
            "body_page_numbers": [],
            "cut_page": document.cut_page,
            "cut_reason": document.cut_reason,
            "kept_chars": document.kept_chars,
            "excluded_chars": document.excluded_chars,
            "figure_pages_after_cut": document.figure_pages_after_cut,
        },
        "display_columns": [],
        "display_records": [],
        "records": [],
        "unattached": [],
        "conflicts": [],
        "summary": {"rows": 0, "reason": reason},
        "diagnostics": {"total_elapsed_ms": round((time.perf_counter() - started) * 1000, 2)},
    }
