"""Shared contract for trusted SQL filters."""

from __future__ import annotations

import re
from typing import Any

from .column_contract import resolve_logical_column, resolve_physical_column


_VALID_OPERATORS = {"=", "!=", ">", "<", ">=", "<=", "LIKE", "NOT LIKE", "IN", "IS", "IS NOT", "BETWEEN"}
_EFFICIENCY_VALUES = {"high": "High", "medium": "Medium", "low": "Low", "n/a": "N/A", "na": "N/A"}
_RNA_TYPE_VALUES = {"dsrna": "dsRNA", "sirna": "siRNA", "hprna": "hpRNA", "mirna": "miRNA", "shrna": "shRNA", "ds-sirna": "ds-siRNA"}
_APPLICATION_VALUES = {
    "injection": "Injection",
    "feeding": "Feeding",
    "spray": "Spray",
    "spraying": "Spraying",
    "immersion": "Immersion",
    "soaking": "Soaking",
    "transfection": "Transfection",
}
_STAGE_VALUES = {
    "larva": "Larva/Nymph",
    "nymph": "Larva/Nymph",
    "larva/nymph": "Larva/Nymph",
    "egg": "Egg",
    "pupa": "Pupa",
    "adult": "Adult",
}


def normalize_operator(operator: str | None) -> str:
    op = str(operator or "=").strip().upper()
    return op if op in _VALID_OPERATORS else "="


def canonicalize_filter(
    item: dict[str, Any],
    schema_index,
    tables: list[str] | tuple[str, ...] | None = None,
    *,
    entity_index=None,
    gene_index=None,
) -> dict[str, Any] | None:
    """Return a canonical filter dict or None if the filter is invalid."""
    if not isinstance(item, dict):
        return None
    raw_column = str(item.get("column") or "").strip()
    if not raw_column:
        return None

    table_scope = list(tables or [])
    physical = None
    for table in table_scope:
        physical = resolve_physical_column(schema_index, table, raw_column)
        if physical:
            break
    if not physical:
        physical = schema_index.resolve_column(raw_column)
    if not physical:
        return None

    column = resolve_logical_column(physical)
    operator = normalize_operator(item.get("operator"))
    value = item.get("value")
    if operator in {"IS", "IS NOT"} and value is None:
        canonical_value = None
    else:
        canonical_value = canonicalize_filter_value(column, value, entity_index=entity_index, gene_index=gene_index)
        if canonical_value in (None, ""):
            return None

    result = {"column": column, "operator": operator, "value": canonical_value}
    for key in ("_confidence", "_source"):
        if key in item:
            result[key] = item[key]
    return result


def canonicalize_filter_value(column: str, value: Any, *, entity_index=None, gene_index=None) -> Any:
    if value is None:
        return None
    if isinstance(value, list):
        return [canonicalize_filter_value(column, item, entity_index=entity_index, gene_index=gene_index) for item in value]
    text = str(value).strip()
    if not text:
        return None

    if column == "Target Pest":
        alias = _species_alias(text)
        if alias:
            return alias
        if entity_index is not None:
            matches = entity_index.search(text, top_k=1, entity_type="species")
            if matches and matches[0].get("score", 0) >= 0.6:
                return matches[0]["canonical_name"]
        return text if len(text) > 2 else None

    if column == "Target Gene":
        if gene_index is not None:
            matches = gene_index.search(text, top_k=1)
            if matches and matches[0].get("score", 0) >= 0.6:
                return matches[0]["canonical_name"]
        return text if len(text) > 1 else None

    lowered = re.sub(r"\s+", " ", text.lower())
    if column in {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"}:
        return _EFFICIENCY_VALUES.get(lowered)
    if column == "RNA Type":
        return _RNA_TYPE_VALUES.get(lowered, text)
    if column == "Pest Developmental Stage":
        return _STAGE_VALUES.get(lowered, text)
    if column == "Application Method":
        return _APPLICATION_VALUES.get(lowered, text[:1].upper() + text[1:])
    if column == "Relative mRNA Level" and lowered.startswith(("reduced", "reduction", "decreased", "down-regulat")):
        return "reduced"
    return text


def dedupe_filters(filters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    seen = set()
    for item in filters:
        key = filter_key(item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def filter_key(item: dict[str, Any]) -> tuple[str, str, str]:
    operator = normalize_operator(item.get("operator"))
    value = "" if operator in {"IS", "IS NOT"} and item.get("value") is None else str(item.get("value")).lower()
    return (str(item.get("column") or ""), operator, value)


def filters_match(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    if not isinstance(expected, dict) or not isinstance(actual, dict):
        return False
    if str(expected.get("column") or "") != str(actual.get("column") or ""):
        return False
    expected_op = normalize_operator(expected.get("operator"))
    actual_op = normalize_operator(actual.get("operator"))
    if expected_op != actual_op:
        return False
    if expected_op in {"IS", "IS NOT"}:
        return True
    if "value" not in expected:
        return True
    return str(expected.get("value")).lower() == str(actual.get("value")).lower()


def missing_filters(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in expected
        if isinstance(item, dict) and not any(filters_match(item, actual_item) for actual_item in actual if isinstance(actual_item, dict))
    ]


def _species_alias(value: str) -> str | None:
    normalized = re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()
    aliases = {
        "colorado potato beetle": "Leptinotarsa decemlineata",
        "colorado potato": "Leptinotarsa decemlineata",
    }
    return aliases.get(normalized)
