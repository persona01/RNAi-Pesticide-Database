"""Registry for assistant tools used by LLM tool-plan proposals."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from .contracts.execution import ToolSuccess
from .contracts.plan import (
    AnswerInput,
    ClarifyInput,
    DataAggregateInput,
    DataCompareInput,
    DataQueryInput,
    OpenTableInput,
    SchemaLookupInput,
    SummarizeInput,
)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    requires_sql_compile: bool = False
    can_parallel: bool = True
    allowed_dependencies: tuple[str, ...] = (
        "independent",
        "shared_scope",
        "result_dependent",
        "comparison_dependent",
        "postprocess_dependent",
        "clarification_dependent",
    )
    input_contract: type[BaseModel] | None = None
    output_contract: type[BaseModel] = ToolSuccess
    metadata: dict[str, Any] = field(default_factory=dict)


class ToolRegistry:
    """Single source of truth for production tool names."""

    def __init__(self, specs: list[ToolSpec] | None = None):
        self._specs: dict[str, ToolSpec] = {}
        for spec in specs or _default_specs():
            self.register(spec)

    def register(self, spec: ToolSpec) -> None:
        self._specs[spec.name] = spec

    def resolve_name(self, name: str | None) -> str | None:
        text = str(name or "").strip()
        return text if text in self._specs else None

    def get(self, name: str | None) -> ToolSpec | None:
        resolved = self.resolve_name(name)
        if not resolved:
            return None
        return self._specs.get(resolved)

def _default_specs() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="data.query_records",
            requires_sql_compile=True,
            input_contract=DataQueryInput,
        ),
        ToolSpec(
            name="data.aggregate_records",
            requires_sql_compile=True,
            input_contract=DataAggregateInput,
        ),
        ToolSpec(
            name="data.compare_records",
            requires_sql_compile=True,
            input_contract=DataCompareInput,
        ),
        ToolSpec(name="data.lookup_schema", input_contract=SchemaLookupInput),
        ToolSpec(name="assistant.answer_concept", can_parallel=True, input_contract=AnswerInput),
        ToolSpec(name="assistant.clarify", can_parallel=False, input_contract=ClarifyInput),
        ToolSpec(name="assistant.summarize_results", can_parallel=False, input_contract=SummarizeInput),
        ToolSpec(name="ui.open_table", can_parallel=True, input_contract=OpenTableInput),
    ]
