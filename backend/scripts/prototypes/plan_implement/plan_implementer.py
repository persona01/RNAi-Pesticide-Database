from __future__ import annotations

from typing import Any

from .implement_tools import ImplementTools
from .models import ImplementedPlan, ImplementationRequest, ImplementTrace
from .tool_chain_compiler import ToolChainCompiler


class PlanImplementer:
    """Prototype-only executor for internal implementation tool chains."""

    def __init__(self, compiler: ToolChainCompiler | None = None, tools: ImplementTools | None = None):
        self.compiler = compiler or ToolChainCompiler()
        self.tools = tools or ImplementTools()

    def implement(self, request: ImplementationRequest | dict[str, Any]) -> ImplementedPlan:
        if isinstance(request, dict):
            request = ImplementationRequest.from_plan(request)
        plan = request.to_plan()
        trace = ImplementTrace(request=request.to_plan())
        errors: list[dict[str, Any]] = []
        for step in self.compiler.compile(request):
            fn = getattr(self.tools, step.name)
            before = _compact_plan(plan)
            try:
                plan, step_errors = fn(plan, trace, **step.params)
            except Exception as exc:
                step_errors = [{"code": "tool_exception", "path": [step.name], "message": str(exc)[:300]}]
            errors.extend(step_errors)
            trace.steps.append({
                **step.to_dict(),
                "input": before,
                "output": _compact_plan(plan),
                "error_count": len(step_errors),
            })
            if step_errors and step.name.startswith("validate"):
                break
        return ImplementedPlan(implemented_plan=plan, trace=trace, contract_errors=errors)


def _compact_plan(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "tool": plan.get("tool"),
        "task_type": plan.get("task_type"),
        "tables": list(plan.get("tables") or []),
        "filters": list(plan.get("filters") or []),
        "select": list(plan.get("select") or []),
        "group_by": list(plan.get("group_by") or []),
        "aggregations": list(plan.get("aggregations") or []),
        "order_by": list(plan.get("order_by") or []),
        "limit": plan.get("limit"),
    }

