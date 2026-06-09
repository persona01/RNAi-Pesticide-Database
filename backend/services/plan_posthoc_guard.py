"""Posthoc guard for LLM-generated plan proposals.

The guard checks proposals against trusted slots, semantic IR, route prior,
tool contracts, and SQL compilation. It does not fill missing plan fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .filter_contract import missing_filters
from .tool_registry import ToolRegistry


_SQL_LEGACY_TOOL = "sql_query"
_DATA_TOOLS = {"data.query_records", "data.aggregate_records", "data.compare_records"}


@dataclass
class GuardResult:
    status: str
    hard_missing: list[dict[str, Any]] = field(default_factory=list)
    soft_missing: list[dict[str, Any]] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    hallucinations: list[dict[str, Any]] = field(default_factory=list)
    missing_score: float = 0.0
    bounded_slot_coverage: dict[str, Any] = field(default_factory=dict)
    tool_schema_errors: list[dict[str, Any]] = field(default_factory=list)
    sql_compile_status: dict[str, Any] = field(default_factory=dict)
    accepted_plan: dict[str, Any] = field(default_factory=dict)

    def to_regeneration_payload(self) -> dict[str, Any]:
        return {
            "hard_missing": self.hard_missing,
            "soft_missing": self.soft_missing,
            "conflicts": self.conflicts,
            "hallucinations": self.hallucinations,
            "missing_score": self.missing_score,
            "bounded_slot_coverage": self.bounded_slot_coverage,
            "tool_schema_errors": self.tool_schema_errors,
            "sql_compile_status": self.sql_compile_status,
        }


class PlanPosthocGuard:
    def __init__(
        self,
        *,
        tool_registry: ToolRegistry | None = None,
        sql_builder=None,
        regenerate_threshold: float = 0.15,
        reject_threshold: float = 0.35,
    ):
        self.tool_registry = tool_registry or ToolRegistry()
        self.sql_builder = sql_builder
        self.regenerate_threshold = regenerate_threshold
        self.reject_threshold = reject_threshold

    def validate(self, plan: dict[str, Any], evidence: dict[str, Any], *, second_pass: bool = False) -> GuardResult:
        fixed = _normalize_plan_shape(plan)
        hard_missing: list[dict[str, Any]] = []
        soft_missing: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        hallucinations: list[dict[str, Any]] = []
        schema_errors: list[dict[str, Any]] = []
        sql_compile_status: dict[str, Any] = {}

        tool = fixed.get("tool")
        spec = self.tool_registry.get(tool)
        if not spec:
            hard_missing.append({"field": "tool", "code": "unknown_tool", "actual": tool})
        else:
            fixed["tool"] = spec.name if not self.tool_registry.is_legacy_alias(tool) else tool

        route_prior = dict(evidence.get("route_prior") or {})
        requires_sql = bool(route_prior.get("requires_sql"))
        is_data_tool = _is_data_tool(tool, self.tool_registry)
        if requires_sql and not is_data_tool:
            conflicts.append({"field": "tool", "code": "route_prior_tool_mismatch", "expected": "data tool", "actual": tool})

        trusted = _normalize_trusted_slots(evidence.get("trusted_slots") or {})
        semantic_ir = dict(evidence.get("semantic_ir") or {})
        input_obj = _input_obj(fixed)

        if is_data_tool:
            if not input_obj.get("task_type"):
                hard_missing.append({"field": "task_type", "code": "missing_task_type"})
            if not input_obj.get("tables"):
                hard_missing.append({"field": "tables", "code": "missing_tables"})
            trusted_tables = [str(item).strip().lower() for item in trusted.get("tables") or [] if str(item).strip()]
            plan_tables = [str(item).strip().lower() for item in input_obj.get("tables") or [] if str(item).strip()]
            if trusted_tables and plan_tables and not set(plan_tables).intersection(trusted_tables):
                conflicts.append({"field": "tables", "code": "trusted_table_conflict", "expected": trusted_tables, "actual": plan_tables})
            semantic_shape = str(semantic_ir.get("shape") or "").strip().lower()
            task_type = str(input_obj.get("task_type") or "").strip().lower()
            if semantic_shape and task_type and semantic_shape != task_type:
                conflicts.append({"field": "task_type", "code": "semantic_shape_conflict", "expected": semantic_shape, "actual": task_type})

        coverage = _bounded_slot_coverage(trusted.get("filters") or [], input_obj.get("filters") or [])
        for item in coverage["missing_slots"]:
            hard_missing.append({"field": "filters", "code": "missing_trusted_filter", "expected": item})

        if is_data_tool:
            soft_missing.extend(_soft_missing(input_obj))
            if self.sql_builder and not hard_missing and not conflicts:
                try:
                    self.sql_builder.build(_legacy_sql_plan(fixed))
                    sql_compile_status = {"status": "compiled"}
                except Exception as exc:
                    schema_errors.append({"field": "sql", "code": "sql_compile_failure", "message": str(exc)[:300]})
                    sql_compile_status = {"status": "failed", "error": str(exc)[:300]}

        missing_score = _missing_score(soft_missing)
        if schema_errors or conflicts:
            status = "reject" if second_pass else "regenerate"
        elif hard_missing:
            status = "reject" if second_pass else "regenerate"
        elif missing_score > (self.reject_threshold if second_pass else self.regenerate_threshold):
            status = "reject" if second_pass else "regenerate"
        else:
            status = "accept"

        return GuardResult(
            status=status,
            hard_missing=hard_missing,
            soft_missing=soft_missing,
            conflicts=conflicts,
            hallucinations=hallucinations,
            missing_score=missing_score,
            bounded_slot_coverage=coverage,
            tool_schema_errors=schema_errors,
            sql_compile_status=sql_compile_status,
            accepted_plan=fixed if status == "accept" else {},
        )


def _normalize_plan_shape(plan: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan or {})
    if "input" not in fixed:
        fixed["input"] = {
            "tables": list(fixed.get("tables") or []),
            "filters": list(fixed.get("filters") or []),
            "select": list(fixed.get("select") or []),
            "group_by": list(fixed.get("group_by") or []),
            "aggregations": list(fixed.get("aggregations") or []),
            "order_by": list(fixed.get("order_by") or []),
            "limit": fixed.get("limit"),
            "task_type": fixed.get("task_type") or fixed.get("intent"),
        }
    return fixed


def _input_obj(plan: dict[str, Any]) -> dict[str, Any]:
    input_value = plan.get("input")
    if isinstance(input_value, dict):
        return input_value
    return {}


def _is_data_tool(tool: str | None, registry: ToolRegistry) -> bool:
    resolved = registry.resolve_name(tool)
    return tool == _SQL_LEGACY_TOOL or resolved in _DATA_TOOLS


def _normalize_trusted_slots(value: dict[str, Any]) -> dict[str, Any]:
    slots = dict(value or {})
    return {
        **slots,
        "tables": list(slots.get("tables") or slots.get("trusted_tables") or []),
        "filters": [dict(item) for item in list(slots.get("filters") or slots.get("trusted_filters") or []) if isinstance(item, dict)],
    }


def _bounded_slot_coverage(expected_filters: list[dict[str, Any]], plan_filters: list[dict[str, Any]]) -> dict[str, Any]:
    expected = [dict(item) for item in expected_filters if isinstance(item, dict)]
    actual = [dict(item) for item in plan_filters if isinstance(item, dict)]
    missing = missing_filters(expected, actual)
    covered = max(0, len(expected) - len(missing))
    total = len(expected)
    return {
        "required_total": total,
        "covered": covered,
        "missing": len(missing),
        "coverage_rate": 1.0 if total == 0 else covered / total,
        "missing_slots": missing,
        "extra_untrusted_filters": [],
        "conflicts": [],
    }


def _soft_missing(input_obj: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    task_type = str(input_obj.get("task_type") or "").strip().lower()
    fields = [("limit", 1)]
    if task_type in {"list", "lookup"}:
        fields.append(("select", 2))
    if task_type in {"rank", "distribution"}:
        fields.extend((("group_by", 2), ("aggregations", 3), ("order_by", 1)))
    if task_type == "count":
        fields.append(("aggregations", 3))
    for field, weight in fields:
        value = input_obj.get(field)
        if value in (None, "", []) and field != "limit":
            result.append({"field": field, "weight": weight, "code": f"missing_{field}"})
        elif field == "limit" and not isinstance(value, int):
            result.append({"field": field, "weight": weight, "code": "missing_limit"})
    return result


def _missing_score(items: list[dict[str, Any]]) -> float:
    total_weight = 9
    return sum(int(item.get("weight") or 0) for item in items) / total_weight


def _legacy_sql_plan(plan: dict[str, Any]) -> dict[str, Any]:
    input_obj = _input_obj(plan)
    return {
        "tool": "sql_query",
        "task_type": input_obj.get("task_type") or plan.get("task_type") or plan.get("intent"),
        "tables": list(input_obj.get("tables") or []),
        "filters": list(input_obj.get("filters") or []),
        "select": list(input_obj.get("select") or []),
        "group_by": list(input_obj.get("group_by") or []),
        "aggregations": list(input_obj.get("aggregations") or []),
        "order_by": list(input_obj.get("order_by") or []),
        "limit": input_obj.get("limit"),
    }
