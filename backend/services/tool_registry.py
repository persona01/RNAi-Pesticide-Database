"""Registry for assistant tools used by LLM tool-plan proposals."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolSpec:
    name: str
    legacy_aliases: tuple[str, ...] = ()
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
    required_input_fields: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


class ToolRegistry:
    """Single source of truth for production tool names and legacy aliases."""

    def __init__(self, specs: list[ToolSpec] | None = None):
        self._specs: dict[str, ToolSpec] = {}
        self._aliases: dict[str, str] = {}
        for spec in specs or _default_specs():
            self.register(spec)

    def register(self, spec: ToolSpec) -> None:
        self._specs[spec.name] = spec
        self._aliases[spec.name] = spec.name
        for alias in spec.legacy_aliases:
            self._aliases[alias] = spec.name

    def resolve_name(self, name: str | None) -> str | None:
        return self._aliases.get(str(name or "").strip())

    def get(self, name: str | None) -> ToolSpec | None:
        resolved = self.resolve_name(name)
        if not resolved:
            return None
        return self._specs.get(resolved)

    def is_legacy_alias(self, name: str | None) -> bool:
        text = str(name or "").strip()
        resolved = self._aliases.get(text)
        return bool(resolved and resolved != text)


def _default_specs() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="data.query_records",
            legacy_aliases=("sql_query",),
            requires_sql_compile=True,
            required_input_fields=("tables",),
        ),
        ToolSpec(
            name="data.aggregate_records",
            requires_sql_compile=True,
            required_input_fields=("tables", "aggregations"),
        ),
        ToolSpec(
            name="data.compare_records",
            requires_sql_compile=True,
            required_input_fields=("tables",),
        ),
        ToolSpec(name="data.lookup_schema"),
        ToolSpec(name="assistant.answer_concept", legacy_aliases=("answer",), can_parallel=True),
        ToolSpec(name="assistant.clarify", legacy_aliases=("clarify",), can_parallel=False),
        ToolSpec(name="assistant.summarize_results", can_parallel=False),
        ToolSpec(name="ui.open_table", legacy_aliases=("open_table",), can_parallel=True),
    ]
