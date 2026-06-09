"""Execute implemented request subplans with dependency awareness."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable


PARALLEL_DEPENDENCIES = {"independent", "shared_scope"}
ORDERED_DEPENDENCIES = {"result_dependent", "comparison_dependent", "postprocess_dependent", "clarification_dependent"}


@dataclass
class PlanGraphExecutionResult:
    subplan_id: str
    question: str
    plan: dict[str, Any]
    execution_result: Any = None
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
    """Execute implemented subplans without rebuilding skeletons."""

    def __init__(self, executor=None, *, max_workers: int = 4):
        self.executor = executor
        self.max_workers = max_workers

    def execute(
        self,
        subplans: list[dict[str, Any]],
        execute_plan: Callable[[dict[str, Any]], Any] | None = None,
    ) -> list[PlanGraphExecutionResult]:
        execute = execute_plan or self._execute_with_tool_executor
        results: dict[str, PlanGraphExecutionResult] = {}
        ordered = [_normalize_subplan(item, idx) for idx, item in enumerate(subplans)]

        parallel = [item for item in ordered if item.get("dependency") in PARALLEL_DEPENDENCIES and not item.get("depends_on")]
        deferred = [item for item in ordered if item not in parallel]

        with ThreadPoolExecutor(max_workers=max(1, self.max_workers)) as pool:
            futures = {pool.submit(self._run_one, item, execute): item for item in parallel}
            for future in as_completed(futures):
                result = future.result()
                results[result.subplan_id] = result

        for item in deferred:
            result = self._run_dependent(item, results, execute)
            results[result.subplan_id] = result

        return [results[item["id"]] for item in ordered if item["id"] in results]

    def _execute_with_tool_executor(self, plan: dict[str, Any]) -> Any:
        if not self.executor:
            raise RuntimeError("PlanGraphExecutor requires an executor or execute_plan callback.")
        return self.executor.execute(plan)

    def _run_dependent(
        self,
        plan: dict[str, Any],
        completed: dict[str, PlanGraphExecutionResult],
        execute: Callable[[dict[str, Any]], Any],
    ) -> PlanGraphExecutionResult:
        dependency = plan.get("dependency")
        if dependency == "clarification_dependent":
            return _envelope(plan, status="clarified", error="Awaiting user clarification")
        if dependency == "postprocess_dependent":
            if not any(item.status == "success" for item in completed.values()):
                return _envelope(plan, status="failed", error="No grounded results available for analysis")
            return _envelope(plan, status="postprocess")
        missing = [dep for dep in list(plan.get("depends_on") or []) if completed.get(dep) is None or completed[dep].status != "success"]
        if missing:
            return _envelope(plan, status="failed", error=f"Dependency not met: {', '.join(missing)}")
        return self._run_one(plan, execute)

    def _run_one(self, plan: dict[str, Any], execute: Callable[[dict[str, Any]], Any]) -> PlanGraphExecutionResult:
        try:
            if plan.get("tool") in {"answer", "open_table", "clarify"}:
                return _envelope(plan, status="success")
            result = execute(plan)
            try:
                result.subquestion_id = plan.get("id")
                result.subquestion_index = plan.get("metadata", {}).get("sub_index")
            except Exception:
                pass
            return _envelope(
                plan,
                status="success",
                execution_result=result,
                row_count=int(getattr(result, "row_count", 0) or 0),
                sql_compile_status={"status": "executed", "tool": plan.get("tool")},
            )
        except Exception as exc:
            return _envelope(plan, status="failed", error=str(exc)[:300], sql_compile_status={"status": "failed", "error": str(exc)[:300]})


def _normalize_subplan(plan: dict[str, Any], idx: int) -> dict[str, Any]:
    fixed = dict(plan or {})
    fixed["id"] = str(fixed.get("id") or f"p{idx + 1}")
    fixed["question"] = str(fixed.get("question") or fixed["id"])
    fixed["dependency"] = str(fixed.get("dependency") or "independent").strip().lower()
    fixed["depends_on"] = [str(item) for item in list(fixed.get("depends_on") or [])]
    metadata = dict(fixed.get("metadata") or {})
    metadata.setdefault("sub_index", idx)
    fixed["metadata"] = metadata
    return fixed


def _envelope(
    plan: dict[str, Any],
    *,
    status: str,
    execution_result: Any = None,
    error: str | None = None,
    sql_compile_status: dict[str, Any] | None = None,
    row_count: int = 0,
) -> PlanGraphExecutionResult:
    return PlanGraphExecutionResult(
        subplan_id=str(plan.get("id") or ""),
        question=str(plan.get("question") or ""),
        plan=plan,
        execution_result=execution_result,
        status=status,
        error=error,
        sql_compile_status=dict(sql_compile_status or {}),
        row_count=row_count,
    )
