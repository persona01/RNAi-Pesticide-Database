from __future__ import annotations

from typing import Any

from .contracts import EvidenceItem
from .tool_specs import TOOL_SPEC_REGISTRY


def planner_evidence_summary(item: EvidenceItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "evidence_role": item.evidence_role,
        "summary": item.summary,
        "outputs": tuple((TOOL_SPEC_REGISTRY.get(item.tool).output_slots or {}).keys())
        if TOOL_SPEC_REGISTRY.get(item.tool) else (),
        "preview_values": usable_values(item),
        "reason_code": item.reason_code,
    }


def usable_values(item: EvidenceItem) -> list[dict[str, Any]]:
    facts = item.facts
    values = facts.get("candidates") or facts.get("ranked_items") or facts.get("distribution_items") or []
    return [trim_obj(value) for value in values[:8]]


def compact_params(params: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "field_concept", "field_concepts", "effect_fields", "scope", "query", "limit",
    )
    return {
        key: trim_obj(params[key])
        for key in keys
        if key in params and params[key] not in (None, "", [], (), {})
    }


def judge_facts(item: EvidenceItem) -> dict[str, Any]:
    facts = item.facts
    tool = item.tool
    if tool in {
        "entity_value_search", "gene_value_search",
        "enum_value_search", "reference_value_search",
    }:
        values = facts.get("candidates") or facts.get("matches") or []
        return {"candidates": trim_rows(values), "candidate_count": len(values)}
    if tool == "top_values":
        rows = facts.get("ranked_items") or facts.get("items") or []
        return {"ranked_items": trim_rows(rows), "total_returned": len(rows)}
    if tool == "value_distribution":
        rows = facts.get("distribution_items") or facts.get("items") or []
        return {"distribution_items": trim_rows(rows), "total_returned": len(rows)}
    if tool == "field_pair_counts":
        rows = facts.get("pairs") or facts.get("pair_items") or []
        return {"pairs": trim_rows(rows), "total_returned": len(rows)}
    if tool in {"count_records", "count_by_field_value"}:
        return compact_facts(facts, ("count", "total", "counts", "value", "field_concept"))
    if tool in {"rows_by_filters", "rows_by_ids", "text_field_search", "raw_effect_records"}:
        rows = facts.get("rows") or facts.get("records") or facts.get("items") or []
        if tool == "text_field_search":
            return {"rows": trim_text_rows(rows), "total_returned": len(rows)}
        return {"rows": trim_rows(rows, 3), "total_returned": len(rows)}
    if tool.startswith("compare_"):
        rows = facts.get("comparisons") or facts.get("items") or []
        return {"comparisons": trim_rows(rows), "total_returned": len(rows)}
    if tool == "effect_numeric_extract":
        numeric = facts.get("effect_records") or facts.get("numeric_items") or []
        raw = facts.get("raw_effect_records") or facts.get("raw_effect_items") or []
        qualitative_without_number = [
            row for row in raw if isinstance(row, dict)
        ]
        metrics = facts.get("metrics_seen") or sorted({
            str(row.get("metric")) for row in numeric if isinstance(row, dict) and row.get("metric")
        })
        return {
            "records_examined": facts.get("records_examined", len(numeric) + len(raw)),
            "numeric_items_top": trim_effect_rows(numeric, 5),
            "raw_effect_items_top": trim_effect_rows(raw, 5),
            "qualitative_without_number_top": trim_effect_rows(qualitative_without_number, 5),
            "unparsed_count": facts.get("unparsed_count", len(raw)),
            "qualitative_without_number_count": facts.get(
                "qualitative_without_number_count", len(qualitative_without_number)
            ),
            "metrics_seen": list(metrics)[:8],
        }
    return trim_obj(facts)


def composer_evidence_summary(item: EvidenceItem) -> dict[str, Any]:
    facts = judge_facts(item)
    return {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "summary": item.summary,
        "facts": facts,
        "numeric_atoms": numeric_atoms(item, facts),
        "executed_tables": list(item.executed_tables),
    }


def numeric_atoms(item: EvidenceItem, projected_facts: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    facts = projected_facts or judge_facts(item)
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
    if item.tool == "effect_numeric_extract":
        for row in facts.get("numeric_items_top") or []:
            if isinstance(row, dict):
                _append_atom(
                    atoms, "effect", row.get("value"),
                    metric=row.get("metric"), unit=row.get("unit"), direction=row.get("direction"),
                )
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
    return [trim_obj(row) for row in rows[:limit]]


def trim_text_rows(rows: Any, limit: int = 3) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        return []
    keys = ("id", "target_pest", "target_gene", "matched_field", "matched_text")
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
        "metric", "value", "unit",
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
        return {str(key): trim_obj(item, depth + 1) for key, item in list(value.items())[:12]}
    if isinstance(value, (list, tuple)):
        return [trim_obj(item, depth + 1) for item in list(value)[:8]]
    if isinstance(value, str) and len(value) > 320:
        return value[:317] + "..."
    return value


def compact_facts(facts: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: trim_obj(facts[key]) for key in keys if key in facts}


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
