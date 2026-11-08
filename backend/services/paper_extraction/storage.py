"""Write an extraction result into the existing Reader tables.

The new path keeps its own result shape; this module is the only bridge to the
storage contract the workbench already reads (``ai-reader-entry-evidence``:
entries, evidence variants, projections). No table schema changes.

The ``Mixed`` column is display-only and is stored in ``unprojected_fields`` so
it never becomes a database column.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SCHEMA_VERSION = "ai-reader-entry-evidence"


def _digest(prefix: str, payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
    return f"{prefix}_{hashlib.sha256(encoded.encode('utf-8')).hexdigest()[:20]}"


def _genes(value: str) -> list[str]:
    parts = re.split(r"\s*(?:\+|;|,|\band\b)\s*", value or "", flags=re.IGNORECASE)
    return [re.sub(r"\s+", " ", item).strip() for item in parts if item.strip()]


def _pages(positions: dict) -> list[int]:
    pages = set()
    for position in (positions or {}).values():
        match = re.match(r"^p(\d+)", str(position).strip())
        if match:
            pages.add(int(match.group(1)))
    return sorted(pages)


def _review_flags(row: dict) -> list[str]:
    flags = []
    for issue in row.get("issues") or []:
        reason = str(issue.get("reason") or "")
        if reason and reason not in flags:
            flags.append(reason)
    return flags


def to_entry_evidence(result: dict) -> dict:
    """Convert one extraction result into the stored envelope."""
    entries: dict[str, dict] = {}
    variants: dict[str, dict] = {}
    projections: dict[str, dict] = []
    quarantined: list[dict] = []

    for index, row in enumerate(result.get("display_records") or [], start=1):
        record = dict(row.get("record") or {})
        if "Mixed" in record:
            record.pop("Mixed")
        category = str(record.get("Category") or "").strip().casefold()
        genes = _genes(str(record.get("Target Gene") or ""))
        sequence = re.sub(r"[^A-Za-z]", "", str(record.get("RNA Pesticide sequence") or "")).upper()

        if not category:
            # Without a category the row cannot be placed in a table; keep the data
            # but do not project it.
            quarantined.append({
                "candidate_id": f"row{index:03d}",
                "category": "uncertain",
                "record": record,
                "source_pages": _pages(row.get("positions") or {}),
                "reason": "category_missing",
                "gate_level": "hard",
            })
            continue

        if not genes:
            quarantined.append({
                "candidate_id": f"row{index:03d}",
                "category": category,
                "record": record,
                "source_pages": _pages(row.get("positions") or {}),
                "reason": "identity_missing_target_gene",
                "gate_level": "hard",
            })
            continue

        entry_id = _digest("entry", {"genes": sorted(g.casefold() for g in genes),
                                     "sequence": sequence})
        entry = entries.setdefault(entry_id, {
            "entry_id": entry_id,
            "target_genes": genes,
            "rna_sequence": sequence,
            "sequence_status": "reported_exact" if sequence else "not_reported",
            "categories": [],
            "validation_status": "validated",
            "review_flags": [],
        })
        if category not in entry["categories"]:
            entry["categories"].append(category)

        identity = {
            "pest": record.get("Target Pest"),
            "stage": record.get("Pest Developmental Stage"),
            "duration": record.get("Duration"),
            "method": record.get("Application Method"),
            "delivery": record.get("Delivery Material"),
            "feeding": record.get("Feeding Material"),
            "rna_type": record.get("RNA Type"),
        }
        variant_id = _digest("variant", {"entry": entry_id, "identity": identity})
        flags = _review_flags(row)
        status = "needs_review" if flags else "validated"

        variant = variants.setdefault(variant_id, {
            "evidence_variant_id": variant_id,
            "entry_id": entry_id,
            "candidate_id": f"row{index:03d}",
            "category": category,
            "record": record,
            "source_pages": _pages(row.get("positions") or {}),
            "owner_binding": {
                "target_genes": genes,
                "measured_genes": [],
                "source_quote": "",
                "quote_status": "missing",
            },
            "validation_status": status,
            "review_flags": flags,
            "unprojected_fields": [
                {"field": "mixed", "raw_value": entry_text, "reason": "condition_unbound"}
                for entry_text in (row.get("mixed") or "").split("|") if entry_text.strip()
            ],
            "gate_decisions": [],
        })
        variants[variant_id] = variant
        if flags:
            entry["validation_status"] = "needs_review"
            for flag in flags:
                if flag not in entry["review_flags"]:
                    entry["review_flags"].append(flag)

        projection_id = _digest("projection", {"entry": entry_id, "variant": variant_id})
        projections.append({
            "projection_id": projection_id,
            "entry_id": entry_id,
            "evidence_variant_id": variant_id,
            "category": category,
            "validation_status": status,
            "review_flags": flags,
            "record": record,
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "pipeline_version": "paper-extraction",
        "prompt_version": str(result.get("prompt_version") or ""),
        "policy_version": "paper-extraction-policy",
        "document_id": str((result.get("document") or {}).get("path") or ""),
        "entries": list(entries.values()),
        "evidence_variants": list(variants.values()),
        "db_projections": projections,
        "quarantined_candidates": quarantined,
        "gate_decisions": [],
        "diagnostics": {
            "summary": result.get("summary") or {},
            "document": result.get("document") or {},
            "unattached": result.get("unattached") or [],
        },
    }


def save(conn, submission_id: int, result: dict, *, policy_version: str | None = None) -> dict:
    """Persist one extraction result into the Reader tables on ``conn``.

    The caller owns the transaction: commit after this returns, or roll back to
    discard the write.
    """
    from backend_operator.ai_reader_repository import persist_ai_reader_entities

    payload = to_entry_evidence(result)
    persist_ai_reader_entities(
        conn,
        submission_id=int(submission_id),
        result=payload,
        policy_version=policy_version or payload["policy_version"],
    )
    return {
        "submission_id": int(submission_id),
        "entries": len(payload["entries"]),
        "evidence_variants": len(payload["evidence_variants"]),
        "projections": len(payload["db_projections"]),
        "quarantined": len(payload["quarantined_candidates"]),
    }
