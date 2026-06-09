"""Build frontend search chips from validated SQL plans.

The output is a response annotation only. It must not influence routing,
planning, validation, or SQL generation.
"""

from __future__ import annotations


SUPPORTED_OPERATORS = {"=", "IN"}


class SearchableFocusBuilder:
    """Extract browser-searchable focus chips from a final validated plan.

    Chips are sorted by relevance to the original query so that the first
    chip is the most contextually appropriate default search target.
    """

    def build(self, plan, original_query: str = "") -> list[dict]:
        plan_payload = _plan_payload(plan)
        if not plan_payload or plan_payload.get("tool") not in {"data.query_records", "data.aggregate_records", "data.compare_records"}:
            return []

        input_obj = plan_payload.get("input") if isinstance(plan_payload.get("input"), dict) else {}
        candidates = self._positive_filter_candidates(input_obj.get("filters", []))
        if not candidates:
            return []

        deduped = self._dedupe(candidates)
        return self._sort_by_relevance(deduped, original_query)

    def _positive_filter_candidates(self, filters: object) -> list[dict]:
        if not isinstance(filters, (list, tuple)):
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
                        "label": f"{column} → {normalized}",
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

    @staticmethod
    def _score(item: dict, query_lower: str) -> int:
        col = (item.get("column") or "").lower()
        val = (item.get("value") or "").lower()
        score = 0
        if col and col in query_lower:
            score += 2
        if val and val in query_lower:
            score += 1
        return score

    def _sort_by_relevance(self, candidates: list[dict], query: str) -> list[dict]:
        if not query:
            return candidates
        q = query.lower()
        return sorted(candidates, key=lambda c: self._score(c, q), reverse=True)


def _plan_payload(plan) -> dict:
    subplan = getattr(plan, "subplan", None)
    if subplan is not None:
        input_obj = getattr(subplan, "input", None)
        if hasattr(input_obj, "model_dump"):
            input_payload = input_obj.model_dump(mode="python")
        elif isinstance(input_obj, dict):
            input_payload = dict(input_obj)
        else:
            input_payload = {}
        return {
            "tool": getattr(subplan, "tool", None),
            "intent": getattr(subplan, "intent", None),
            "input": input_payload,
        }
    if isinstance(plan, dict):
        if isinstance(plan.get("input"), dict):
            return plan
        legacy_input = {
            key: plan.get(key)
            for key in ("tables", "filters", "select", "aggregations", "group_by", "order_by", "limit")
            if key in plan
        }
        return {"tool": plan.get("tool"), "intent": plan.get("intent") or plan.get("task_type"), "input": legacy_input}
    return {}
