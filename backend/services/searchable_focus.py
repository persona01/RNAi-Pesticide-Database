"""Build frontend search chips from validated SQL plans.

The output is a response annotation only. It must not influence routing,
planning, validation, or SQL generation.
"""

from __future__ import annotations


PRIMARY_COLUMNS = {
    "Target Pest",
    "Target Gene",
    "Reference",
    "PMID",
    "DOI",
}

SECONDARY_COLUMNS = {
    "Knockdown Efficiency",
    "RNAi Efficiency on Phenotype",
    "RNA Type",
    "Pest Developmental Stage",
    "Gene Type",
    "Application Method",
    "Delivery Material",
    "Feeding Material",
    "Transformation Method",
    "Vector",
    "Microbe Category",
}

SUPPORTED_OPERATORS = {"=", "IN"}


class SearchableFocusBuilder:
    """Extract browser-searchable focus chips from a final validated plan."""

    def build(self, plan: dict | None) -> list[dict]:
        if not isinstance(plan, dict) or plan.get("tool") != "sql_query":
            return []

        candidates = self._positive_filter_candidates(plan.get("filters", []))
        if not candidates:
            return []

        primary = [item for item in candidates if item["column"] in PRIMARY_COLUMNS]
        selected = primary or [item for item in candidates if item["column"] in SECONDARY_COLUMNS]
        return self._dedupe(selected)

    def _positive_filter_candidates(self, filters: object) -> list[dict]:
        if not isinstance(filters, list):
            return []

        candidates: list[dict] = []
        for item in filters:
            if not isinstance(item, dict):
                continue
            column = str(item.get("column") or "").strip()
            operator = str(item.get("operator") or "").strip().upper()
            if not column or operator not in SUPPORTED_OPERATORS:
                continue

            values = item.get("value")
            if operator == "IN" and isinstance(values, list):
                iterable = values
            else:
                iterable = [values]

            for value in iterable:
                normalized = str(value or "").strip()
                if not normalized:
                    continue
                candidates.append(
                    {
                        "label": f"{column} · {normalized}",
                        "value": normalized,
                        "column": column,
                        "operator": operator,
                        "source": "validated_plan_filter",
                    }
                )
        return candidates

    def _dedupe(self, items: list[dict]) -> list[dict]:
        seen: set[tuple[str, str]] = set()
        result: list[dict] = []
        for item in items:
            key = (str(item.get("column") or ""), str(item.get("value") or ""))
            if key in seen:
                continue
            seen.add(key)
            result.append(item)
        return result
