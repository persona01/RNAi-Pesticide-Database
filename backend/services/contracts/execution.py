from __future__ import annotations

from typing import Any, Annotated, Literal, Union

from pydantic import Field, model_validator

from .common import ContractModel


class CompiledQuery(ContractModel):
    source_plan_id: str
    sql: str
    params: tuple[Any, ...]
    tables: tuple[str, ...]
    applied_filter_fingerprints: tuple[str, ...]
    limit: int

    @model_validator(mode="after")
    def validate_read_only(self):
        normalized = self.sql.strip().upper()
        if not (normalized.startswith("SELECT") or normalized.startswith("WITH")):
            raise ValueError("CompiledQuery must be read-only")
        return self


class ToolSuccess(ContractModel):
    status: Literal["success"] = "success"
    tool: str
    result_kind: Literal["rows", "schema", "text", "navigation", "clarification"]
    subplan_id: str
    columns: tuple[str, ...] = ()
    rows: tuple[dict[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def row_count(self) -> int:
        return len(self.rows)


class ToolFailure(ContractModel):
    status: Literal["failure"] = "failure"
    tool: str
    subplan_id: str
    code: str
    retryable: bool
    stage: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)


ToolResult = Annotated[Union[ToolSuccess, ToolFailure], Field(discriminator="status")]
