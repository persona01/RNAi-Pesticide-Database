from __future__ import annotations

from typing import Any

from .plan_vocabulary_normalizer import PlanVocabularyNormalizer


HIGH_VALUE_SHAPES = {"rank", "count", "compare", "distribution"}


class RepairGate:
    """Deterministic gate for deciding when a repair pass is worth trying."""

    HARD_CODES = {
        "invalid_tool",
        "invalid_task_type",
        "missing_tables",
        "missing_trusted_filter",
    }

    @classmethod
    def should_repair(
        cls,
        case: dict[str, Any],
        plan: dict[str, Any],
        errors: list[dict[str, Any]],
        trusted_filters: list[dict[str, Any]],
    ) -> bool:
        if any(error.get("code") in cls.HARD_CODES for error in errors):
            return True

        query = str(case.get("question") or "").lower()
        plan = PlanVocabularyNormalizer.plan(plan)
        task_type = str(plan.get("task_type") or "")
        tool = str(plan.get("tool") or "")

        if tool in {"answer", "open_table", "clarify"}:
            return False

        high_value_signals = {
            "rank": ["top", "rank", "highest", "most", "best"],
            "compare": ["compare", "comparison", "versus", " vs "],
            "distribution": ["distribution", "breakdown", "group by"],
        }
        for expected, terms in high_value_signals.items():
            if task_type != expected and any(term in query for term in terms):
                return True

        if str(case.get("layer") or "") == "T7":
            if task_type in {"rank", "distribution"} and plan.get("aggregations"):
                aliases = {str(item.get("alias") or "") for item in plan.get("aggregations") or [] if isinstance(item, dict)}
                order_by = [item for item in list(plan.get("order_by") or []) if isinstance(item, dict)]
                if aliases and not any(item.get("column") in aliases for item in order_by):
                    return True
            for item in list(plan.get("filters") or []):
                if isinstance(item, dict) and str(item.get("operator") or "").upper() in {"IS", "IS NOT"} and item.get("value") is not None:
                    return True

        for trusted in trusted_filters:
            if not cls._contains_filter(list(plan.get("filters") or []), trusted):
                return True

        return False

    @staticmethod
    def _contains_filter(filters: list[dict[str, Any]], expected: dict[str, Any]) -> bool:
        for actual in filters:
            if not isinstance(actual, dict):
                continue
            if expected.get("column") and actual.get("column") != expected.get("column"):
                continue
            if expected.get("operator") and str(actual.get("operator", "=")).upper() != str(expected.get("operator", "=")).upper():
                continue
            if "value" in expected and str(actual.get("value")).lower() != str(expected.get("value")).lower():
                continue
            return True
        return False
