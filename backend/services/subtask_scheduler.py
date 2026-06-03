"""Schedule sub-tasks based on dependency types.

Handles ordering and shared state between sub-tasks:
  - independent tasks: can run in parallel (serial for first version)
  - shared_scope: canonicalize scope once, share across tasks
  - result_dependent: previous results feed into next skeleton
  - clarification_dependent: blocked until user responds
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .multi_task_decomposer import DependencyType, SubQuestion
from .plan_skeleton_builder import PlanSkeleton
from .query_shape_resolver import Operation


@dataclass
class SubTaskResult:
    """Result of executing a single sub-task."""
    subquestion: SubQuestion
    skeleton: PlanSkeleton | None = None
    plan: dict | None = None
    execution_result: Any = None  # ToolResult
    response: dict | None = None
    error: str | None = None
    status: str = "pending"  # pending, running, success, failed, clarified


@dataclass
class MultiTaskContext:
    """Shared context for multi-task execution."""
    original_query: str
    sub_questions: list[SubQuestion]
    results: list[SubTaskResult] = field(default_factory=list)
    shared_scope: dict = field(default_factory=dict)  # canonical tables, entities, values
    session_key: str = "default"
    conversation_history: list = field(default_factory=list)

    @property
    def is_multi_task(self) -> bool:
        return len(self.sub_questions) > 1

    def get_completed_results(self) -> list[SubTaskResult]:
        return [r for r in self.results if r.status == "success"]

    def get_failed_results(self) -> list[SubTaskResult]:
        return [r for r in self.results if r.status == "failed"]

    def get_pending_count(self) -> int:
        return sum(1 for r in self.results if r.status == "pending")


class SubTaskScheduler:
    """Orchestrates sub-task execution respecting dependencies."""

    def __init__(self, skeleton_builder=None, validator=None, executor=None):
        self.skeleton_builder = skeleton_builder
        self.validator = validator
        self.executor = executor

    def schedule(self, context: MultiTaskContext) -> list[SubTaskResult]:
        """Order sub-tasks by dependency and return executable sequence."""
        # Initialize results
        context.results = [
            SubTaskResult(subquestion=sq)
            for sq in context.sub_questions
        ]

        # Sort by dependency: independent first, then dependent
        ordered = self._topological_sort(context)
        return ordered

    def _topological_sort(self, context: MultiTaskContext) -> list[SubTaskResult]:
        """Simple topological sort: independent → shared_scope → others."""
        results = list(context.results)

        def _priority(r: SubTaskResult) -> int:
            dep = r.subquestion.dependency
            if dep in (DependencyType.INDEPENDENT, DependencyType.SHARED_SCOPE):
                return 0
            if dep == DependencyType.RESULT_DEPENDENT:
                return 2
            if dep == DependencyType.CLARIFICATION_DEPENDENT:
                return 3
            return 1

        results.sort(key=_priority)
        return results

    def execute_serial(
        self,
        context: MultiTaskContext,
        build_skeleton_fn,
        execute_plan_fn,
    ) -> MultiTaskContext:
        """Execute sub-tasks serially, respecting dependencies.

        Args:
            context: Multi-task execution context
            build_skeleton_fn: (query, hints) -> PlanSkeleton
            execute_plan_fn: (plan_dict) -> response_dict
        """
        ordered = self.schedule(context)

        for task_result in ordered:
            sq = task_result.subquestion
            task_result.status = "running"

            try:
                # Check if blocked by clarification
                if sq.dependency == DependencyType.CLARIFICATION_DEPENDENT:
                    task_result.status = "clarified"
                    task_result.error = "Awaiting user clarification"
                    continue

                if sq.dependency == DependencyType.POSTPROCESS_DEPENDENT:
                    grounded_results = context.get_completed_results()
                    if not grounded_results:
                        task_result.status = "failed"
                        task_result.error = "No grounded results available for analysis"
                    else:
                        task_result.status = "postprocess"
                    continue

                # Check result dependency
                if sq.dependency == DependencyType.RESULT_DEPENDENT:
                    deps_met = all(
                        context.results[idx].status == "success"
                        for idx in sq.depends_on_indices
                        if 0 <= idx < len(context.results)
                    )
                    if not deps_met:
                        task_result.status = "failed"
                        task_result.error = "Dependency not met"
                        continue

                # Build skeleton (with shared scope if applicable)
                hints = dict(context.shared_scope)
                if sq.dependency == DependencyType.RESULT_DEPENDENT:
                    # Enrich hints with previous results
                    for idx in sq.depends_on_indices:
                        prev = context.results[idx]
                        if prev.execution_result:
                            hints["previous_result"] = _extract_previous_context(prev)

                skeleton = build_skeleton_fn(sq.text, hints)
                task_result.skeleton = skeleton

                # Convert to plan dict and execute
                plan = skeleton.to_plan_dict()
                task_result.plan = plan

                if plan.get("tool") in {"clarify", "answer", "open_table"}:
                    execution_result = execute_plan_fn(plan)
                    task_result.execution_result = execution_result
                    task_result.status = "success"
                    continue

                if self.validator:
                    plan = self.validator.validate_and_fix_plan(plan)
                    self.validator.validate(plan)
                    task_result.plan = plan

                execution_result = execute_plan_fn(plan)
                if hasattr(execution_result, "tool"):
                    task_result.execution_result = execution_result
                    # Preserve sub-task provenance when available.
                    try:
                        execution_result.subquestion_index = sq.index
                    except Exception:
                        pass
                else:
                    task_result.response = execution_result
                task_result.status = "success"

                # Update shared scope
                if sq.dependency == DependencyType.SHARED_SCOPE:
                    self._update_shared_scope(context, skeleton)

            except Exception as exc:
                task_result.status = "failed"
                task_result.error = str(exc)

        return context

    def _update_shared_scope(self, context: MultiTaskContext, skeleton: PlanSkeleton):
        """Extract canonical values from a completed task for shared scope."""
        if skeleton.tables:
            context.shared_scope.setdefault("table_hints", list(skeleton.tables))
        for slot in skeleton.resolved_slots:
            context.shared_scope.setdefault("resolved_slots", {})[slot.slot] = slot.value


def _extract_previous_context(task_result: SubTaskResult) -> dict:
    """Extract context from a previous task result for downstream tasks."""
    ctx = {}
    if task_result.plan:
        ctx["previous_plan"] = task_result.plan
    if task_result.execution_result:
        er = task_result.execution_result
        if hasattr(er, "rows"):
            ctx["previous_rows"] = er.rows[:5]
        if hasattr(er, "columns"):
            ctx["previous_columns"] = er.columns
    return ctx
