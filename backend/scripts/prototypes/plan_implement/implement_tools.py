from __future__ import annotations

from typing import Any

from scripts.prototypes.llm_tool_planner_eval import PlanContractValidator
from scripts.prototypes.plan_vocabulary_normalizer import PlanVocabularyNormalizer


DEFAULT_RESEARCH_TABLES = ["sigs", "higs", "migs", "vigs", "others"]
DEFAULT_SELECT = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
VALID_TOOLS = {"sql_query", "answer", "open_table", "clarify"}
VALID_TASKS = {"list", "lookup", "count", "rank", "distribution", "compare", "explain", "navigate", "clarify"}


class ImplementTools:
    def __init__(self):
        self.validator = PlanContractValidator()

    def normalize(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = PlanVocabularyNormalizer.plan(plan)
        errors: list[dict[str, Any]] = []
        tool = fixed.get("tool")
        task_type = fixed.get("task_type")
        if tool not in VALID_TOOLS:
            errors.append({"code": "invalid_tool", "path": ["tool"], "actual": tool})
        if task_type not in VALID_TASKS:
            errors.append({"code": "invalid_task_type", "path": ["task_type"], "actual": task_type})
        fixed.setdefault("filters", [])
        fixed.setdefault("select", [])
        fixed.setdefault("group_by", [])
        fixed.setdefault("aggregations", [])
        fixed.setdefault("order_by", [])
        fixed.setdefault("tables", [])
        fixed.setdefault("metadata", {})
        trace.artifacts["normalized_plan"] = dict(fixed)
        return fixed, errors

    def apply_trusted_constraints(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        metadata = dict(fixed.get("metadata") or {})
        trusted = metadata.get("trusted_constraints") or {}
        trusted_filters = [dict(item) for item in list(trusted.get("filters") or []) if isinstance(item, dict)]
        if trusted.get("tables") and not fixed.get("tables"):
            fixed["tables"] = [str(item).strip().lower() for item in trusted.get("tables") or [] if str(item).strip()]
        merged = list(fixed.get("filters") or [])
        for item in trusted_filters:
            if not _contains_filter(merged, item):
                merged.append(item)
        if merged:
            fixed["filters"] = merged
        trace.artifacts["trusted_filters_applied"] = trusted_filters
        return fixed, []

    def resolve_scope(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        errors: list[dict[str, Any]] = []
        if fixed.get("tool") == "sql_query" and not fixed.get("tables"):
            semantic_ir = (fixed.get("metadata") or {}).get("semantic_ir") or {}
            tables = [str(item).strip().lower() for item in list(semantic_ir.get("tables") or []) if str(item).strip()]
            if tables:
                fixed["tables"] = tables
            else:
                errors.append({"code": "missing_tables", "path": ["tables"]})
        trace.artifacts["resolved_tables"] = list(fixed.get("tables") or [])
        return fixed, errors

    def resolve_projection(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        if fixed.get("tool") != "sql_query":
            return fixed, []
        if fixed.get("task_type") in {"list", "lookup"} and not fixed.get("select"):
            metadata = fixed.get("metadata") or {}
            semantic_ir = metadata.get("semantic_ir") or {}
            select = list(semantic_ir.get("select") or [])
            fixed["select"] = select or list(DEFAULT_SELECT)
        trace.artifacts["resolved_select"] = list(fixed.get("select") or [])
        return fixed, []

    def resolve_grouping(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        if not fixed.get("group_by"):
            semantic_ir = (fixed.get("metadata") or {}).get("semantic_ir") or {}
            group_by = list(semantic_ir.get("group_by") or [])
            if not group_by:
                group_by = list(fixed.get("select") or [])[:1]
            fixed["group_by"] = group_by or ["Target Gene"]
        if not fixed.get("select"):
            fixed["select"] = list(fixed.get("group_by") or [])
        trace.artifacts["resolved_group_by"] = list(fixed.get("group_by") or [])
        return fixed, []

    def apply_count_aggregation(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        if not fixed.get("aggregations"):
            fixed["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "count"}]
        trace.artifacts["resolved_aggregations"] = list(fixed.get("aggregations") or [])
        return fixed, []

    def apply_ordering(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        aliases = [
            str(item.get("alias") or "")
            for item in list(fixed.get("aggregations") or [])
            if isinstance(item, dict) and item.get("alias")
        ]
        order_by = [dict(item) for item in list(fixed.get("order_by") or []) if isinstance(item, dict)]
        if aliases and not any(item.get("column") in aliases for item in order_by):
            order_by = [{"column": aliases[0], "direction": "DESC"}]
        fixed["order_by"] = order_by
        trace.artifacts["resolved_order_by"] = order_by
        return fixed, []

    def apply_limit(self, plan: dict[str, Any], trace, *, limit: int | None = None, default_limit: int | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        if limit is not None:
            fixed["limit"] = limit
        elif not isinstance(fixed.get("limit"), int):
            fixed["limit"] = default_limit if default_limit is not None else 50
        trace.artifacts["resolved_limit"] = fixed.get("limit")
        return fixed, []

    def build_compare_cohorts(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        metadata = dict(fixed.get("metadata") or {})
        contract = metadata.get("compare_contract") or {}
        if not contract:
            contract = (metadata.get("trusted_constraints") or {}).get("compare_contract") or {}
        if contract:
            metadata["compare_contract"] = dict(contract)
            fixed["metadata"] = metadata
        trace.artifacts["compare_contract"] = dict(contract)
        return fixed, []

    def apply_compare_projection(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        fixed = dict(plan)
        metadata = fixed.get("metadata") or {}
        contract = metadata.get("compare_contract") or {}
        axis = contract.get("compare_axis")
        if axis:
            if not fixed.get("select"):
                fixed["select"] = [axis]
            if not fixed.get("group_by"):
                fixed["group_by"] = [axis]
            if not fixed.get("aggregations"):
                fixed["aggregations"] = []
            if fixed.get("aggregations") and not fixed.get("order_by"):
                alias = fixed["aggregations"][0].get("alias") or "count"
                fixed["order_by"] = [{"column": alias, "direction": "DESC"}]
        trace.artifacts["compare_projection"] = {
            "select": list(fixed.get("select") or []),
            "group_by": list(fixed.get("group_by") or []),
        }
        return fixed, []

    def validate_contract(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        trusted = ((plan.get("metadata") or {}).get("trusted_constraints") or {}).get("filters") or []
        errors = self.validator.validate(plan, trusted_filters=list(trusted))
        trace.artifacts["validation_errors"] = [dict(item) for item in errors]
        return plan, errors

    def validate_non_sql_contract(self, plan: dict[str, Any], trace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        errors: list[dict[str, Any]] = []
        if plan.get("tool") not in {"answer", "open_table", "clarify"}:
            errors.append({"code": "invalid_non_sql_tool", "path": ["tool"], "actual": plan.get("tool")})
        trace.artifacts["validation_errors"] = [dict(item) for item in errors]
        return plan, errors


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
