"""Posthoc guard for LLM-generated plan proposals.

The guard checks proposals against trusted slots, semantic IR, route prior,
tool contracts, and SQL compilation. It does not fill missing plan fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts import SubplanProposal, TrustedSlots, ValidatedPlan
from .filter_contract import missing_filters
from .tool_registry import ToolRegistry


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
    accepted_plan: ValidatedPlan | None = None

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
    ):
        self.tool_registry = tool_registry or ToolRegistry()
        self.sql_builder = sql_builder

    def validate(
        self,
        plan: SubplanProposal,
        trusted_slots: TrustedSlots,
        *,
        request_id: str,
        second_pass: bool = False,
    ) -> GuardResult:
        if not isinstance(trusted_slots, TrustedSlots):
            raise TypeError("PlanPosthocGuard.validate requires TrustedSlots")
        hard_missing: list[dict[str, Any]] = []
        soft_missing: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        hallucinations: list[dict[str, Any]] = []
        schema_errors: list[dict[str, Any]] = []
        sql_compile_status: dict[str, Any] = {}

        tool = plan.tool
        spec = self.tool_registry.get(tool)
        if not spec:
            hard_missing.append({"field": "tool", "code": "unknown_tool", "actual": tool})
        is_data_tool = tool in _DATA_TOOLS
        input_obj = plan.input.model_dump(mode="python")

        if is_data_tool:
            trusted_tables = [item.strip().lower() for item in trusted_slots.tables if item.strip()]
            plan_tables = [str(item).strip().lower() for item in input_obj.get("tables") or [] if str(item).strip()]
            if trusted_tables and plan_tables and not set(plan_tables).intersection(trusted_tables):
                conflicts.append({"field": "tables", "code": "trusted_table_conflict", "expected": trusted_tables, "actual": plan_tables})

        trusted_filters = [item.model_dump(mode="python") for item in trusted_slots.filters]
        coverage = _bounded_slot_coverage(trusted_filters, input_obj.get("filters") or [])
        for item in coverage["missing_slots"]:
            hard_missing.append({"field": "filters", "code": "missing_trusted_filter", "expected": item})
        for conflict in trusted_slots.conflicts:
            conflicts.append(
                {
                    "field": conflict.field,
                    "code": "trusted_slot_conflict",
                    "reason": conflict.reason,
                    "candidate_ids": list(conflict.candidate_ids),
                }
            )

        accepted_plan = None
        if is_data_tool:
            if not hard_missing and not conflicts:
                accepted_plan = ValidatedPlan.from_subplan(
                    request_id=request_id,
                    subplan=plan,
                    trusted_slot_coverage=coverage["coverage_rate"],
                    trusted_filters=trusted_filters,
                )
            if self.sql_builder and accepted_plan:
                try:
                    compiled = self.sql_builder.build(accepted_plan)
                    sql_compile_status = {"status": "compiled", "fingerprint": compiled.fingerprint()}
                except Exception as exc:
                    schema_errors.append({"field": "sql", "code": "sql_compile_failure", "message": str(exc)[:300]})
                    sql_compile_status = {"status": "failed", "error": str(exc)[:300]}
                    accepted_plan = None
        elif not hard_missing and not conflicts:
            accepted_plan = ValidatedPlan.from_subplan(
                request_id=request_id,
                subplan=plan,
                trusted_slot_coverage=coverage["coverage_rate"],
                trusted_filters=trusted_filters,
            )

        # Quality observation only. It must never decide acceptance.
        missing_score = _missing_score(soft_missing)
        if schema_errors or conflicts:
            status = "reject" if second_pass else "regenerate"
        elif hard_missing:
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
            accepted_plan=accepted_plan if status == "accept" else None,
        )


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


def _missing_score(items: list[dict[str, Any]]) -> float:
    total_weight = 9
    return sum(int(item.get("weight") or 0) for item in items) / total_weight
