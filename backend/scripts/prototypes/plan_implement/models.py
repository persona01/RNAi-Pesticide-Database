from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ImplementationRequest:
    tool: str = ""
    task_type: str = ""
    tables: list[str] = field(default_factory=list)
    filters: list[dict[str, Any]] = field(default_factory=list)
    select: list[str] = field(default_factory=list)
    group_by: list[str] = field(default_factory=list)
    aggregations: list[dict[str, Any]] = field(default_factory=list)
    order_by: list[dict[str, Any]] = field(default_factory=list)
    limit: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_plan(
        cls,
        plan: dict[str, Any] | None,
        *,
        evidence: dict[str, Any] | None = None,
    ) -> "ImplementationRequest":
        plan = dict(plan or {})
        evidence = dict(evidence or {})
        metadata = dict(plan.get("metadata") or {})
        trusted_slots = evidence.get("trusted_slots") or {}
        if trusted_slots:
            metadata.setdefault("trusted_constraints", {
                "tables": list(trusted_slots.get("tables") or []),
                "filters": list(trusted_slots.get("filters") or []),
                "compare_contract": dict(trusted_slots.get("compare_contract") or {}),
            })
        semantic_ir = evidence.get("semantic_ir") or {}
        if semantic_ir:
            metadata.setdefault("semantic_ir", dict(semantic_ir))
        compare_contract = (
            metadata.get("compare_contract")
            or (metadata.get("trusted_constraints") or {}).get("compare_contract")
            or semantic_ir.get("compare_contract")
            or {}
        )
        if compare_contract:
            metadata["compare_contract"] = dict(compare_contract)
        trusted_tables = list((metadata.get("trusted_constraints") or {}).get("tables") or [])
        semantic_tables = list(semantic_ir.get("tables") or [])
        inferred_task = str(plan.get("task_type") or semantic_ir.get("shape") or "")
        inferred_tool = str(plan.get("tool") or "")
        if not inferred_tool and (trusted_tables or semantic_tables or inferred_task in {"list", "lookup", "count", "rank", "distribution", "compare"}):
            inferred_tool = "sql_query"
        return cls(
            tool=inferred_tool,
            task_type=inferred_task,
            tables=[
                str(item).strip().lower()
                for item in list(plan.get("tables") or trusted_tables or semantic_tables)
                if str(item).strip()
            ],
            filters=[dict(item) for item in list(plan.get("filters") or []) if isinstance(item, dict)],
            select=[str(item).strip() for item in list(plan.get("select") or []) if str(item).strip()],
            group_by=[str(item).strip() for item in list(plan.get("group_by") or []) if str(item).strip()],
            aggregations=[dict(item) for item in list(plan.get("aggregations") or []) if isinstance(item, dict)],
            order_by=[dict(item) for item in list(plan.get("order_by") or []) if isinstance(item, dict)],
            limit=plan.get("limit") if isinstance(plan.get("limit"), int) else None,
            metadata=metadata,
        )

    def to_plan(self) -> dict[str, Any]:
        plan = {
            "tool": self.tool,
            "task_type": self.task_type,
            "tables": list(self.tables),
            "filters": [dict(item) for item in self.filters],
            "select": list(self.select),
            "group_by": list(self.group_by),
            "aggregations": [dict(item) for item in self.aggregations],
            "order_by": [dict(item) for item in self.order_by],
            "metadata": dict(self.metadata),
        }
        if self.limit is not None:
            plan["limit"] = self.limit
        return plan


@dataclass(frozen=True)
class ImplementStep:
    name: str
    input_keys: list[str] = field(default_factory=list)
    output_key: str = "plan"
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "input_keys": list(self.input_keys),
            "output_key": self.output_key,
            "params": dict(self.params),
        }


@dataclass
class ImplementTrace:
    request: dict[str, Any]
    steps: list[dict[str, Any]] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": self.request,
            "steps": list(self.steps),
            "artifacts": dict(self.artifacts),
            "warnings": list(self.warnings),
        }


@dataclass
class ImplementedPlan:
    implemented_plan: dict[str, Any]
    trace: ImplementTrace
    contract_errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "implemented_plan": self.implemented_plan,
            "trace": self.trace.to_dict(),
            "contract_errors": [dict(item) for item in self.contract_errors],
        }
