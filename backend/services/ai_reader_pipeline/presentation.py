"""Public AI Reader response presenter.

Internal evidence and provenance stay server-side.  This module is the only
place where an internal pipeline run becomes an API response.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from .policy import database_field_map_for_category
from .record_labels import label_public_records


PUBLIC_SCHEMA_VERSION = "ai-reader-result"


@lru_cache(maxsize=8)
def _public_record_fields(category: str = "") -> frozenset[str]:
    """Return the physical/public columns for one category only."""
    registry_path = Path(__file__).resolve().parents[2] / "config" / "schema_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    fields = {"Category"}
    for metadata in registry.get("base_fields", {}).values():
        fields.add(str(metadata.get("db_column") or ""))
    for table_fields in ([registry.get("specific_fields", {}).get(category, {})] if category else []):
        for metadata in table_fields.values():
            fields.add(str(metadata.get("db_column") or ""))
    if category:
        fields.update(database_field_map_for_category(category).values())
    fields.discard("")
    return frozenset(fields)


def _public_projection(projection: Mapping[str, Any]) -> dict[str, Any]:
    raw_record = projection.get("record") if isinstance(projection.get("record"), Mapping) else {}
    category = str(projection.get("category") or "").casefold()
    record = {
        str(key): value
        for key, value in raw_record.items()
        if str(key) in _public_record_fields(category)
    }
    category = str(projection.get("category") or record.get("Category") or "")
    if category:
        record["Category"] = category
    return {
        "projection_id": str(projection.get("projection_id") or ""),
        "entry_id": str(projection.get("entry_id") or ""),
        "evidence_variant_id": str(projection.get("evidence_variant_id") or ""),
        "category": category,
        "validation_status": str(
            projection.get("validation_status") or "needs_review"
        ),
        "review_flags": [
            str(item)
            for item in (projection.get("review_flags") or [])
            if str(item)
        ],
        "record": record,
    }


def build_public_result(
    internal_run: Mapping[str, Any],
    *,
    classification: Mapping[str, Any],
    document: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the sole public result shape from an internal pipeline run."""
    projections = [
        _public_projection(item)
        for item in internal_run.get("db_projections", [])
        if isinstance(item, Mapping)
    ]
    columns: list[str] = []
    for projection in projections:
        for field in projection["record"]:
            if field not in columns:
                columns.append(field)
    entries = [
        item for item in internal_run.get("entries", []) if isinstance(item, Mapping)
    ]
    evidence_variants = [
        item
        for item in internal_run.get("evidence_variants", [])
        if isinstance(item, Mapping)
    ]
    extraction_diagnostics = (internal_run.get("diagnostics") or {}).get("extraction") or {}
    record_diagnostics = extraction_diagnostics.get("records") or {}
    eligibility_diagnostics = extraction_diagnostics.get("eligibility") or {}
    quarantined_count = int(record_diagnostics.get("quarantined_count") or 0)
    eligibility_uncertain_count = int(eligibility_diagnostics.get("uncertain_count") or 0)
    review_required = any(
        projection["validation_status"] != "validated"
        or projection["review_flags"]
        or projection["category"] == "uncertain"
        for projection in projections
    ) or quarantined_count > 0 or eligibility_uncertain_count > 0
    categories = list(classification.get("categories") or [])
    primary_category = str(classification.get("primary_category") or (categories[0] if categories else ""))
    return label_public_records({
        "schema_version": PUBLIC_SCHEMA_VERSION,
        "pipeline_version": str(internal_run.get("pipeline_version") or internal_run.get("schema_version") or ""),
        "prompt_version": str(internal_run.get("prompt_version") or ""),
        "policy_version": str(internal_run.get("policy_version") or ""),
        "document": {
            "title": str((internal_run.get("publication") or {}).get("title") or ""),
            "doi": str((internal_run.get("publication") or {}).get("doi") or ""),
            "sha256": str(document.get("sha256") or ""),
            "source_file": str(document.get("source_file") or ""),
        },
        "classification": {
            "is_irrelevant": not bool(classification.get("is_relevant", True)),
            "primary_category": primary_category,
            "categories": categories,
            "reasoning": str(classification.get("reasoning") or ""),
        },
        "display_columns": columns,
        "display_records": projections,
        "summary": {
            "entry_count": len(entries),
            "evidence_variant_count": len(evidence_variants),
            "projection_count": len(projections),
            "quarantined_record_count": quarantined_count,
            "eligibility_uncertain_count": eligibility_uncertain_count,
            "needs_review_count": sum(
                projection["validation_status"] != "validated"
                for projection in projections
            ),
            "review_required": bool(review_required or extraction_diagnostics.get("context_incomplete")),
            "context_incomplete": bool(extraction_diagnostics.get("context_incomplete")),
        },
    })


def require_public_result(result: Mapping[str, Any]) -> dict[str, Any]:
    """Return a stored result in the current public shape.

    Completed tasks written before the public version label was removed may
    still contain the old label.  Shape validation lets those records remain
    readable without reintroducing a version-specific runtime branch.
    """
    if not isinstance(result, Mapping):
        raise ValueError("Unsupported stored AI Reader schema.")
    if not isinstance(result.get("display_records"), list):
        raise ValueError("Unsupported stored AI Reader schema.")
    normalized = dict(result)
    normalized["schema_version"] = PUBLIC_SCHEMA_VERSION
    return label_public_records(normalized)
