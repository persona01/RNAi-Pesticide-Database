from __future__ import annotations

from .models import ImplementStep, ImplementationRequest


class ToolChainCompiler:
    """Compile a fixed internal tool chain from a normalized request."""

    SQL_SHAPES = {"list", "lookup", "count", "rank", "distribution", "compare"}
    NON_SQL_TOOLS = {"answer", "open_table", "clarify"}

    def compile(self, request: ImplementationRequest) -> list[ImplementStep]:
        tool = str(request.tool or "")
        task_type = str(request.task_type or "")
        if tool in self.NON_SQL_TOOLS:
            return [
                ImplementStep("normalize"),
                ImplementStep("validate_non_sql_contract"),
            ]
        if task_type in {"list", "lookup"}:
            return [
                ImplementStep("normalize"),
                ImplementStep("apply_trusted_constraints"),
                ImplementStep("resolve_scope"),
                ImplementStep("resolve_projection"),
                ImplementStep("apply_limit"),
                ImplementStep("validate_contract"),
            ]
        if task_type == "count":
            return [
                ImplementStep("normalize"),
                ImplementStep("apply_trusted_constraints"),
                ImplementStep("resolve_scope"),
                ImplementStep("apply_count_aggregation"),
                ImplementStep("apply_limit", params={"limit": 1}),
                ImplementStep("validate_contract"),
            ]
        if task_type == "rank":
            return [
                ImplementStep("normalize"),
                ImplementStep("apply_trusted_constraints"),
                ImplementStep("resolve_scope"),
                ImplementStep("resolve_grouping"),
                ImplementStep("apply_count_aggregation"),
                ImplementStep("apply_ordering"),
                ImplementStep("apply_limit", params={"default_limit": 5}),
                ImplementStep("validate_contract"),
            ]
        if task_type == "distribution":
            return [
                ImplementStep("normalize"),
                ImplementStep("apply_trusted_constraints"),
                ImplementStep("resolve_scope"),
                ImplementStep("resolve_grouping"),
                ImplementStep("apply_count_aggregation"),
                ImplementStep("apply_ordering"),
                ImplementStep("validate_contract"),
            ]
        if task_type == "compare":
            return [
                ImplementStep("normalize"),
                ImplementStep("apply_trusted_constraints"),
                ImplementStep("resolve_scope"),
                ImplementStep("build_compare_cohorts"),
                ImplementStep("apply_compare_projection"),
                ImplementStep("validate_contract"),
            ]
        return [
            ImplementStep("normalize"),
            ImplementStep("validate_contract"),
        ]

