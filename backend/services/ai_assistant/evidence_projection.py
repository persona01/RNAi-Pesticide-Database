from __future__ import annotations

import hashlib
import json
from typing import Any

from .contracts import EvidenceItem
from .tool_specs import TOOL_SPEC_REGISTRY

WORKBENCH_TOOLS = frozenset({"material_evidence_query", "sequence_similarity_search", "table_summary"})


def evidence_unit_metadata(item: EvidenceItem, value: Any, suffix: str) -> dict[str, Any]:
    """Stable unit identity plus full provenance; no scientific inference."""
    row = value if isinstance(value, dict) else {}
    source_kind = row.get("source_kind") or (
        "computation" if item.tool in {"sequence_similarity_search", "table_summary"} else
        "user_material" if item.tool == "material_evidence_query" else "database"
    )
    unit_id = row.get("evidence_unit_id")
    if not unit_id:
        identity = {"tool": item.tool, "source_kind": source_kind,
                    "params": {k: v for k, v in item.source_params.items() if k not in {"offset", "limit"}},
                    "value": {k: v for k, v in row.items() if k not in {"retrieved_at"}} if row else value,
                    "kind": suffix.split(":")[0]}
        digest = hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False,
                                           separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        unit_id = f"unit:{digest}"
    limits = list(row.get("limitations") or ()) + list(row.get("review_flags") or ())
    if not row.get("source_locators"):
        limits.append("Source location was not returned by the executed tool.")
    return {
        "evidence_unit_id": unit_id, "source_kind": source_kind,
        "tool": item.tool, "material_ids": row.get("material_ids", []),
        "material_hashes": row.get("material_hashes", {}), "material_version": row.get("material_version", ""),
        "source_locators": row.get("source_locators", []), "source_details": row.get("source_details", []),
        "conditions": row.get("conditions", row.get("condition_contexts", [])),
        "limitations": list(dict.fromkeys(limits)),
        "parameters": {**item.source_params, **(item.facts.get("parameters") or {}), **(row.get("parameters") or {})},
        "subject_ref": row.get("subject_ref"), "relations": row.get("relations", []),
        "positive_basis": row.get("positive_basis"),
        "validation_status": row.get("validation_status", "unverified"),
        "retrieved_at": row.get("retrieved_at", ""),
    }


def planner_evidence_summary(item: EvidenceItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "evidence_role": item.evidence_role,
        "is_valid": item.is_valid,
        "summary": item.summary,
        "outputs": tuple((TOOL_SPEC_REGISTRY.get(item.tool).output_slots or {}).keys())
        if TOOL_SPEC_REGISTRY.get(item.tool) else (),
        "preview_values": usable_values(item),
        "reason_code": item.reason_code,
    }


def usable_values(item: EvidenceItem) -> list[dict[str, Any]]:
    facts = item.facts
    if item.tool in WORKBENCH_TOOLS:
        # Planning needs returned values and stable references, not repeated
        # source coordinates/hashes. Full records remain available to review.
        return [
            {key: row[key] for key in ("evidence_unit_id", "source_kind", "data", "validation_status") if key in row}
            for row in list(facts.get("rows") or ())[:8]
            if isinstance(row, dict)
        ]
    values = (
        facts.get("candidates")
        or facts.get("ranked_items")
        or facts.get("distribution_items")
        or facts.get("grouped_ranked_items")
        or facts.get("tuple_items")
        or facts.get("rows")
        or facts.get("records")
        or facts.get("effect_records")
        or facts.get("numeric_items")
        or facts.get("raw_effect_records")
        or facts.get("raw_effect_items")
        or facts.get("comparisons")
        or []
    )
    result: list[dict[str, Any]] = []
    for value in values[:8]:
        if isinstance(value, dict) and isinstance(value.get("values"), dict):
            result.append({
                "values": trim_obj(value.get("values")),
                "count": value.get("count"),
                "share": value.get("share"),
            })
        else:
            result.append(trim_obj(value))
    return result


def compact_params(params: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "field_concept", "field_concepts", "effect_fields", "group_field_concept", "rank_field_concept",
        "search_fields", "table_group", "scope", "scopes", "query", "value", "limit", "offset",
        "anchor_refs", "anchor_operator", "path_template_id", "target_type",
        "material_ids", "evidence_ids", "algorithm", "parameters", "column_mapping",
    )
    return {
        key: trim_obj(params[key])
        for key in keys
        if key in params and params[key] not in (None, "", [], (), {})
    }


def judge_facts(item: EvidenceItem) -> dict[str, Any]:
    return _project_facts(item, audience="judge")


def composer_facts(item: EvidenceItem) -> dict[str, Any]:
    return _project_facts(item, audience="composer")


def _project_facts(item: EvidenceItem, *, audience: str) -> dict[str, Any]:
    facts = item.facts
    tool = item.tool
    if tool in WORKBENCH_TOOLS:
        # The tool contract already bounds rows. Preserve full conditions and
        # source coordinates for the single semantic review by Judge.
        rows = list(facts.get("rows") or ())
        result = {"projection_kind": "workbench_evidence_units", "rows": rows,
                "returned_count": facts.get("returned_count", len(rows)),
                "total_count": facts.get("total_count", len(rows)),
                "offset": facts.get("offset", 0), "has_more": facts.get("has_more", False),
                "warnings": list(facts.get("warnings") or ()),
                "parameters": facts.get("parameters", {}),
                }
        # Every workbench row already carries its source, conditions, limits,
        # identity and validation status. Judge does not consume the duplicate
        # unit_metadata array; Composer still needs it for report references.
        if audience != "judge":
            result["unit_metadata"] = [evidence_unit_metadata(item, row, "row") for row in rows]
        return result
    if tool == "graph_evidence_query":
        result = _project_rows(facts.get("rows") or [], audience=audience, text=False, page_meta=facts)
        result.update(count_unit="evidence_unit", warnings=list(facts.get("warnings") or ()),
                      graph_scope="published_public_records", path_template_id=item.source_params.get("path_template_id"))
        return result
    if tool in {
        "entity_value_search", "gene_value_search",
        "enum_value_search", "reference_value_search",
    }:
        values = facts.get("candidates") or facts.get("matches") or []
        canonical_values = facts.get("canonical_candidates") or values
        limit = 3 if audience == "judge" else 10
        projected = trim_rows(values, limit)
        result = {
            "projection_kind": "sampled_candidates" if audience == "judge" else "answerable_candidates",
            "candidates": projected,
            "candidate_count": len(canonical_values),
            "sampled_candidate_count": len(projected),
        }
        if audience != "judge":
            result["candidate_values"] = _row_values(projected)
        return result
    if tool == "top_values":
        rows = facts.get("ranked_items") or facts.get("items") or []
        return _project_ranked_items(
            rows, audience=audience, collection_key="ranked_items",
            projection_kind="sampled_ranked_items", value_key="ranked_values"
        )
    if tool == "value_distribution":
        rows = facts.get("distribution_items") or facts.get("items") or []
        return _project_ranked_items(
            rows, audience=audience, collection_key="distribution_items", projection_kind="sampled_distribution_items",
            value_key="category_values",
        )
    if tool == "grouped_top_values":
        groups = facts.get("grouped_ranked_items") or facts.get("items") or []
        return _project_grouped_ranked_items(
            groups, audience=audience, collection_key="grouped_ranked_items",
            projection_kind="sampled_grouped_ranked_items", value_key="grouped_ranked_values"
        )
    if tool == "field_pair_counts":
        rows = facts.get("pairs") or facts.get("pair_items") or []
        return _project_ranked_items(
            rows, audience=audience, collection_key="pairs", projection_kind="sampled_pairs", value_key="pair_values"
        )
    if tool in {"field_tuple_counts", "field_tuple_distribution"}:
        rows = facts.get("tuple_items") or facts.get("items") or []
        return _project_tuple_items(rows, audience=audience)
    if tool in {"count_records", "count_by_field_value"}:
        return compact_facts(facts, ("count", "total", "counts", "value", "field_concept"))
    if tool in {"rows_by_entity", "rows_by_filters", "rows_by_ids"}:
        rows = facts.get("rows") or facts.get("records") or facts.get("items") or []
        return _project_rows(rows, audience=audience, text=False, page_meta=facts)
    if tool == "text_field_search":
        rows = facts.get("rows") or facts.get("records") or facts.get("items") or []
        return _project_rows(rows, audience=audience, text=True, page_meta=facts)
    if tool.startswith("compare_"):
        rows = facts.get("comparisons") or facts.get("items") or []
        return _project_ranked_items(
            rows, audience=audience, collection_key="comparisons", projection_kind="sampled_comparisons",
            value_key="comparison_values",
        )
    if tool == "effect_numeric_extract":
        numeric = facts.get("effect_records") or facts.get("numeric_items") or []
        raw = facts.get("raw_effect_records") or facts.get("raw_effect_items") or []
        qualitative_without_number = [
            row for row in raw if isinstance(row, dict)
        ]
        metrics = facts.get("metrics_seen") or sorted({
            str(row.get("metric")) for row in numeric if isinstance(row, dict) and row.get("metric")
        })
        limit = 5 if audience == "judge" else 10
        return {
            "projection_kind": "sampled_effect_records" if audience == "judge" else "answerable_effect_records",
            "records_examined": facts.get("records_examined", len(numeric) + len(raw)),
            "numeric_items_top": trim_effect_rows(numeric, limit),
            "raw_effect_items_top": trim_effect_rows(raw, limit),
            "qualitative_without_number_top": trim_effect_rows(qualitative_without_number, limit),
            "unparsed_count": facts.get("unparsed_count", len(raw)),
            "qualitative_without_number_count": facts.get(
                "qualitative_without_number_count", len(qualitative_without_number)
            ),
            "metrics_seen": list(metrics)[:8],
        }
    return trim_obj(facts)


def semantic_provenance_summary(item: EvidenceItem) -> dict[str, Any] | None:
    provenance = item.lineage.semantic_provenance
    if provenance is None:
        return None
    return trim_obj(provenance.model_dump(mode="json", exclude_none=True))


def numeric_atoms(item: EvidenceItem, projected_facts: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    # Claim validation must see the same projection that Composer sees.
    # Using the shorter Judge projection here previously rejected valid ranks
    # and effect values that were present in the answer context.
    facts = projected_facts or composer_facts(item)
    atoms: list[dict[str, Any]] = []
    if item.tool == "value_distribution":
        rows = facts.get("distribution_items") or []
        atoms.append({"kind": "category_count", "value": len(rows)})
        for row in rows:
            if not isinstance(row, dict):
                continue
            category = row.get("value") or row.get("category")
            _append_atom(atoms, "count", row.get("count"), category=category)
            share = _number(row.get("share"))
            if share is not None:
                atoms.append({"kind": "share", "value": share, "category": category})
                atoms.append({"kind": "percentage", "value": share * 100.0, "category": category})
        atoms.append({"kind": "total_percentage", "value": 100.0})
        return with_atom_ids(atoms)
    if item.tool == "grouped_top_values":
        groups = facts.get("grouped_ranked_items") or []
        atoms.append({"kind": "group_count", "value": len(groups)})
        for group in groups:
            if not isinstance(group, dict):
                continue
            _append_atom(atoms, "count", group.get("group_count"), category=group.get("group_value"))
            for row in group.get("ranked_items") or []:
                if not isinstance(row, dict):
                    continue
                _append_atom(
                    atoms, "count", row.get("count"),
                    category=f"{group.get('group_value')}::{row.get('value')}",
                )
        return with_atom_ids(atoms)
    if item.tool == "top_values":
        rows = facts.get("ranked_items") or []
        atoms.append({"kind": "category_count", "value": len(rows)})
        for row in rows:
            if isinstance(row, dict):
                _append_atom(atoms, "count", row.get("count"), category=row.get("value"))
        _append_atom(atoms, "requested_limit", item.source_params.get("limit"))
        for rank in range(1, len(rows) + 1):
            atoms.append({"kind": "rank", "value": float(rank)})
        return with_atom_ids(atoms)
    if item.tool in {"field_tuple_counts", "field_tuple_distribution"}:
        rows = facts.get("tuple_items") or []
        atoms.append({"kind": "tuple_count", "value": len(rows)})
        for row in rows:
            if isinstance(row, dict):
                _append_atom(atoms, "count", row.get("count"), category=_tuple_category(row))
        return with_atom_ids(atoms)
    if item.tool == "effect_numeric_extract":
        for row in facts.get("numeric_items_top") or []:
            if isinstance(row, dict):
                _append_atom(
                    atoms, "effect", row.get("value"),
                    metric=row.get("metric"), unit=row.get("unit"), direction=row.get("direction"),
                )
        return with_atom_ids(atoms)
    if item.tool in {"rows_by_entity", "rows_by_filters", "rows_by_ids", "text_field_search"}:
        _append_atom(atoms, "returned_count", facts.get("returned_count"))
        _append_atom(atoms, "total_count", facts.get("total_count"))
        if "returned_count" not in facts:
            _append_atom(atoms, "row_count", facts.get("total_returned"))
            _append_atom(atoms, "row_count", facts.get("row_count"))
        return with_atom_ids(atoms)
    _collect_numbers(facts, atoms)
    if item.tool.startswith("compare_"):
        atoms.extend(derived_pair_atoms(atoms))
    return with_atom_ids(atoms)


def with_atom_ids(atoms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"atom_id": f"N{index}", **atom}
        for index, atom in enumerate(atoms, start=1)
    ]


def derived_pair_atoms(atoms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    values = [
        float(atom["value"])
        for atom in atoms
        if atom.get("kind") == "number" and isinstance(atom.get("value"), (int, float))
    ]
    derived: list[dict[str, Any]] = []
    for index, left in enumerate(values):
        for right in values[index + 1:]:
            derived.append({"kind": "difference", "value": abs(left - right)})
            if right:
                derived.append({"kind": "ratio", "value": left / right})
                derived.append({"kind": "percentage", "value": left / right * 100.0})
            if left:
                derived.append({"kind": "ratio", "value": right / left})
                derived.append({"kind": "percentage", "value": right / left * 100.0})
    return derived


def trim_rows(rows: Any, limit: int = 5) -> list[Any]:
    if not isinstance(rows, list):
        return []
    projected: list[Any] = []
    for row in rows[:limit]:
        trimmed = trim_obj(row)
        if isinstance(row, dict) and isinstance(trimmed, dict) and "source_table" in row:
            trimmed["source_table"] = trim_obj(row["source_table"])
        projected.append(trimmed)
    return projected


def trim_text_rows(rows: Any, limit: int = 3) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    keys = (
        "id", "target_pest", "target_gene",
        "matched_field", "matched_text", "matched_fields", "matched_texts",
        "source_table",
    )
    return [
        {key: trim_obj(row[key]) for key in keys if key in row}
        for row in rows[:limit]
        if isinstance(row, dict)
    ]


def trim_effect_rows(rows: Any, limit: int = 5) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    keys = (
        "record_id", "id", "target_pest", "target_gene", "raw_text",
        "metric", "value", "unit", "direction",
    )
    return [
        {key: trim_obj(row[key]) for key in keys if key in row}
        for row in rows[:limit]
        if isinstance(row, dict)
    ]


def trim_obj(value: Any, depth: int = 0) -> Any:
    if depth >= 3:
        return "[trimmed]" if isinstance(value, (dict, list, tuple)) else value
    if isinstance(value, dict):
        # Field position is not a semantic boundary. Preserve every named field
        # and bound payload size through value depth, collection length and text
        # length instead.
        return {str(key): trim_obj(item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [trim_obj(item, depth + 1) for item in list(value)[:8]]
    if isinstance(value, str) and len(value) > 320:
        return value[:317] + "..."
    return value


def compact_facts(facts: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: trim_obj(facts[key]) for key in keys if key in facts}


def _project_rows(
    rows: Any,
    *,
    audience: str,
    text: bool,
    page_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(rows, list):
        rows = []
    page_meta = page_meta or {}
    sample_limit = 3 if audience == "judge" else 20
    projected = trim_text_rows(rows, sample_limit) if text else trim_rows(rows, sample_limit)
    ids = _row_ids(projected)
    projected_count = len(projected)
    returned_count = int(page_meta.get("returned_count", len(rows)))
    total_count = int(page_meta.get("total_count", returned_count))
    offset = int(page_meta.get("offset", 0))
    projection_truncated = projected_count < returned_count
    page_truncated = bool(page_meta.get(
        "is_truncated",
        offset > 0 or page_meta.get("has_more", False),
    ))
    pagination = {
        key: page_meta[key]
        for key in ("limit", "has_more", "is_truncated")
        if key in page_meta
    }
    pagination.update({
        "projected_count": projected_count,
        "returned_count": returned_count,
        "total_count": total_count,
        "offset": offset,
        "projection_truncated": projection_truncated,
        "page_truncated": page_truncated,
        "sampled": projection_truncated,
    })
    if audience == "judge":
        return {
            "projection_kind": "sampled_text_matches" if text else "sampled_rows",
            "sampled_rows": projected,
            "sampled_record_ids": ids,
            "sampled_row_count": projected_count,
            "total_returned": returned_count,
            "row_count": returned_count,
            **pagination,
        }
    payload: dict[str, Any] = {
        "projection_kind": "answerable_text_matches" if text else "answerable_rows",
        "rows": projected,
        "record_ids": ids,
        "row_count": returned_count,
        "total_returned": returned_count,
        **pagination,
    }
    if text:
        payload["matched_rows"] = projected
        payload["matched_values"] = [row.get("matched_text") for row in projected if isinstance(row, dict) and row.get("matched_text") not in (None, "")]
    return payload


def _project_ranked_items(
    rows: Any,
    *,
    audience: str,
    collection_key: str,
    projection_kind: str,
    value_key: str | None = None,
) -> dict[str, Any]:
    if not isinstance(rows, list):
        rows = []
    sample_limit = 5 if audience == "judge" else 20
    projected = trim_rows(rows, sample_limit)
    projection_truncated = len(projected) < len(rows)
    result = {
        "projection_kind": projection_kind if audience == "judge" else projection_kind.replace("sampled_", "answerable_"),
        collection_key: projected,
        "total_returned": len(rows),
        "source_count": len(rows),
        "projected_count": len(projected),
        "projection_truncated": projection_truncated,
        "page_truncated": False,
        "sampled": projection_truncated,
        "sampled_count": len(projected),
    }
    if audience != "judge":
        if value_key:
            result[value_key] = _row_values(projected)
    return result


def _project_grouped_ranked_items(
    rows: Any,
    *,
    audience: str,
    collection_key: str,
    projection_kind: str,
    value_key: str | None = None,
) -> dict[str, Any]:
    if not isinstance(rows, list):
        rows = []
    group_limit = 3 if audience == "judge" else 10
    rank_limit = 3 if audience == "judge" else 10
    projected_groups = []
    inner_truncated = False
    for group in rows[:group_limit]:
        if not isinstance(group, dict):
            continue
        ranked_items = trim_rows(group.get("ranked_items"), rank_limit)
        inner_truncated = inner_truncated or len(ranked_items) < len(
            group.get("ranked_items") or ()
        )
        projected_groups.append({
            "group_value": trim_obj(group.get("group_value")),
            "group_count": trim_obj(group.get("group_count")),
            "ranked_items": ranked_items,
        })
    projection_truncated = len(projected_groups) < len(rows) or inner_truncated
    result = {
        "projection_kind": projection_kind if audience == "judge" else projection_kind.replace("sampled_", "answerable_"),
        collection_key: projected_groups,
        "total_returned": len(rows),
        "source_count": len(rows),
        "projected_count": len(projected_groups),
        "projection_truncated": projection_truncated,
        "page_truncated": False,
        "sampled": projection_truncated,
        "sampled_count": len(projected_groups),
    }
    if audience != "judge" and value_key:
        result[value_key] = [
            {
                "group_value": item.get("group_value"),
                "ranked_values": _row_values(item.get("ranked_items") or []),
            }
            for item in projected_groups
        ]
    return result


def _project_tuple_items(rows: Any, *, audience: str) -> dict[str, Any]:
    if not isinstance(rows, list):
        rows = []
    limit = 5 if audience == "judge" else 20
    projected = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        projected.append({
            "values": trim_obj(row.get("values") or {}),
            "count": trim_obj(row.get("count")),
            "share": trim_obj(row.get("share")),
        })
    projection_truncated = len(projected) < len(rows)
    return {
        "projection_kind": "sampled_tuple_items" if audience == "judge" else "answerable_tuple_items",
        "tuple_items": projected,
        "total_returned": len(rows),
        "source_count": len(rows),
        "projected_count": len(projected),
        "projection_truncated": projection_truncated,
        "page_truncated": False,
        "sampled": projection_truncated,
        "sampled_count": len(projected),
    }


def _row_ids(rows: list[Any]) -> list[str]:
    result: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            value = row.get("id")
            if value not in (None, ""):
                result.append(str(value))
    return result[:20]


def _row_values(rows: list[Any]) -> list[str]:
    result: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            value = row.get("value")
            if value not in (None, ""):
                result.append(str(value))
    return result[:20]


def _append_atom(atoms: list[dict[str, Any]], kind: str, value: Any, **metadata: Any) -> None:
    number = _number(value)
    if number is not None:
        atoms.append({"kind": kind, "value": number, **metadata})


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _tuple_category(row: dict[str, Any]) -> str:
    values = row.get("values")
    if not isinstance(values, dict):
        return ""
    parts = []
    for key in sorted(values):
        value = values.get(key)
        if value not in (None, ""):
            parts.append(f"{key}={value}")
    return " | ".join(parts)


def _collect_numbers(value: Any, atoms: list[dict[str, Any]], path: str = "") -> None:
    number = _number(value)
    if number is not None and not isinstance(value, str):
        atoms.append({"kind": "number", "value": number, "path": path})
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _collect_numbers(item, atoms, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _collect_numbers(item, atoms, f"{path}[{index}]")
