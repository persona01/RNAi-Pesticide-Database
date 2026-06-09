"""Deterministic empty-result handling for validated data plans."""

from __future__ import annotations

from .contracts import DataResultResponse, ToolSuccess, ValidatedPlan


class EmptyResultRecovery:
    """Return an explicit empty data result without changing semantic constraints."""

    def __init__(self, executor, error_recovery):
        self.executor = executor
        self.error_recovery = error_recovery

    def recover(self, plan: ValidatedPlan | None, result) -> DataResultResponse | None:
        if not isinstance(result, ToolSuccess) or not plan:
            return None
        if result.row_count > 0 or plan.subplan.tool not in {
            "data.query_records",
            "data.aggregate_records",
            "data.compare_records",
        }:
            return None

        return DataResultResponse(
            contract_version=plan.contract_version,
            request_id=plan.request_id,
            content="No matching records were found for your query.",
            markdown="## Query result\n\nNo matching records were found.",
            tool=result.tool,
            subplan_id=result.subplan_id,
            columns=result.columns,
            rows=(),
            row_count=0,
            warnings=result.warnings,
            sql=result.metadata.get("generated_sql"),
            metadata={"empty_result_recovery": "explicit_empty_result"},
        )
