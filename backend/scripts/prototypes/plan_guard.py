from __future__ import annotations

from typing import Any

from .plan_vocabulary_normalizer import PlanVocabularyNormalizer


class PlanGuard:
    """Normalize and lightly repair deterministic plan contracts."""

    @classmethod
    def guard(cls, plan: dict[str, Any]) -> dict[str, Any]:
        guarded = PlanVocabularyNormalizer.plan(plan)
        if not guarded:
            return {}

        task_type = guarded.get("task_type")
        aggregations = [item for item in list(guarded.get("aggregations") or []) if isinstance(item, dict)]
        if task_type in {"rank", "distribution"} and aggregations:
            aliases = [str(item.get("alias") or "") for item in aggregations if item.get("alias")]
            order_by = [item for item in list(guarded.get("order_by") or []) if isinstance(item, dict)]
            if aliases and not any(item.get("column") in aliases for item in order_by):
                guarded["order_by"] = [{"column": aliases[0], "direction": "DESC"}]

        if task_type == "rank" and not isinstance(guarded.get("limit"), int):
            guarded["limit"] = 5

        filters = []
        for item in list(guarded.get("filters") or []):
            if not isinstance(item, dict):
                continue
            fixed = dict(item)
            operator = str(fixed.get("operator") or "=").upper()
            if operator in {"IS", "IS NOT"}:
                fixed["operator"] = operator
                fixed["value"] = None
            filters.append(fixed)
        if filters:
            guarded["filters"] = filters

        return guarded
