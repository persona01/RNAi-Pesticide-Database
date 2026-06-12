"""Execute validated subplans with dependency awareness."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable

from .contracts import ToolFailure, ToolResult, ValidatedPlan


PARALLEL_DEPENDENCIES = {"independent", "shared_scope"}


@dataclass
class PlanGraphExecutionResult:
    subplan_id: str
    question: str
    plan: ValidatedPlan
    execution_result: ToolResult | None = None
    status: str = "pending"
    error: str | None = None
    sql_compile_status: dict[str, Any] = field(default_factory=dict)
    row_count: int = 0

    def to_normalizer_payload(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "plan": self.plan,
            "tool_result": self.execution_result,
            "status": self.status,
            "error": self.error,
            "subplan_id": self.subplan_id,
            "sql_compile_status": self.sql_compile_status,
            "row_count": self.row_count,
        }


class PlanGraphExecutor:
    def __init__(self, executor=None, *, max_workers: int = 2):
        self.executor = executor
        self.max_workers = max_workers

    def execute(
        self,
        subplans: list[ValidatedPlan],
        execute_plan: Callable[[ValidatedPlan], ToolResult] | None = None,
    ) -> list[PlanGraphExecutionResult]:
        if any(not isinstance(item, ValidatedPlan) for item in subplans):
            raise TypeError("PlanGraphExecutor.execute requires ValidatedPlan items")
        execute = execute_plan or self._execute_with_tool_executor
        results: dict[str, PlanGraphExecutionResult] = {}
        parallel = [
            item
            for item in subplans
            if item.subplan.dependency in PARALLEL_DEPENDENCIES and not item.subplan.depends_on
        ]
        deferred = [item for item in subplans if item not in parallel]

        with ThreadPoolExecutor(max_workers=max(1, self.max_workers)) as pool:
            futures = {pool.submit(self._run_one, item, execute): item for item in parallel}
            for future in as_completed(futures):
                result = future.result()
                results[result.subplan_id] = result

        for item in deferred:
            result = self._run_dependent(item, results, execute)
            results[result.subplan_id] = result

        return [results[item.subplan.subplan_id] for item in subplans]

    def _execute_with_tool_executor(self, plan: ValidatedPlan) -> ToolResult:
        if not self.executor:
            raise RuntimeError("PlanGraphExecutor requires an executor or execute_plan callback.")
        return self.executor.execute(plan)

    def _run_dependent(
        self,
        plan: ValidatedPlan,
        completed: dict[str, PlanGraphExecutionResult],
        execute: Callable[[ValidatedPlan], ToolResult],
    ) -> PlanGraphExecutionResult:
        dependency = plan.subplan.dependency
        if dependency == "clarification_dependent":
            return _envelope(plan, status="clarified", error="Awaiting user clarification")
        if dependency == "postprocess_dependent" and not any(item.status == "success" for item in completed.values()):
            return _envelope(plan, status="failed", error="No grounded results available for analysis")
        missing = [
            dep
            for dep in plan.subplan.depends_on
            if completed.get(dep) is None or completed[dep].status != "success"
        ]
        if missing:
            return _envelope(plan, status="failed", error=f"Dependency not met: {', '.join(missing)}")
        return self._run_one(plan, execute)

    @staticmethod
    def _run_one(
        plan: ValidatedPlan,
        execute: Callable[[ValidatedPlan], ToolResult],
    ) -> PlanGraphExecutionResult:
        try:
            result = execute(plan)
            if isinstance(result, ToolFailure):
                return _envelope(plan, status="failed", execution_result=result, error=result.message)
            return _envelope(
                plan,
                status="success",
                execution_result=result,
                row_count=result.row_count,
                sql_compile_status={"status": "executed", "tool": plan.subplan.tool},
            )
        except Exception as exc:
            return _envelope(
                plan,
                status="failed",
                error=str(exc)[:300],
                sql_compile_status={"status": "failed", "error": str(exc)[:300]},
            )


def _envelope(
    plan: ValidatedPlan,
    *,
    status: str,
    execution_result: ToolResult | None = None,
    error: str | None = None,
    sql_compile_status: dict[str, Any] | None = None,
    row_count: int = 0,
) -> PlanGraphExecutionResult:
    return PlanGraphExecutionResult(
        subplan_id=plan.subplan.subplan_id,
        question=plan.subplan.question,
        plan=plan,
        execution_result=execution_result,
        status=status,
        error=error,
        sql_compile_status=dict(sql_compile_status or {}),
        row_count=row_count,
    )
