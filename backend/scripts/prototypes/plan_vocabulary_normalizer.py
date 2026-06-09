from __future__ import annotations

from typing import Any


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()


class PlanVocabularyNormalizer:
    """Normalize external case and LLM vocabulary into prototype plan vocabulary."""

    TOOL_MAP = {
        "query_database": "sql_query",
        "database_query": "sql_query",
        "sql": "sql_query",
        "concept_answer": "answer",
        "product_help": "answer",
        "frontend_navigation": "open_table",
        "navigate": "open_table",
        "compose_list_plan": "sql_query",
        "compose_count_plan": "sql_query",
        "compose_rank_plan": "sql_query",
        "compose_compare_plan": "sql_query",
        "compose_distribution_plan": "sql_query",
        "compose_explain_plan": "answer",
        "compose_navigation_plan": "open_table",
        "compose_clarify_plan": "clarify",
    }
    TASK_MAP = {
        "ranking": "rank",
        "top": "rank",
        "highest": "rank",
        "most": "rank",
        "comparison": "compare",
        "breakdown": "distribution",
        "instruction": "explain",
    }

    @classmethod
    def tool(cls, value: Any) -> str:
        key = _normalize(value)
        return cls.TOOL_MAP.get(key, key)

    @classmethod
    def task_type(cls, value: Any) -> str:
        key = _normalize(value)
        return cls.TASK_MAP.get(key, key)

    @classmethod
    def plan(cls, plan: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(plan, dict):
            return {}
        normalized = dict(plan)
        if "tool" in normalized:
            normalized["tool"] = cls.tool(normalized.get("tool"))
        if "task_type" in normalized:
            normalized["task_type"] = cls.task_type(normalized.get("task_type"))
        return normalized

    @classmethod
    def case(cls, case: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(case or {})
        if "expected_tool" in normalized:
            normalized["expected_tool"] = cls.tool(normalized.get("expected_tool"))
        if "expected_shape" in normalized:
            normalized["expected_shape"] = cls.task_type(normalized.get("expected_shape"))
        return normalized
