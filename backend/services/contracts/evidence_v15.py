from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class V15Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ToolRequest(V15Model):
    id: str
    tool: Literal[
        "docs_search",
        "schema_snippet",
        "entity_search",
        "gene_search",
        "table_stats",
        "sample_rows",
        "structured_query_readonly",
        "structured_aggregate_readonly",
        "structured_compare_readonly",
    ]
    intent: str
    params: dict[str, Any] = Field(default_factory=dict)


class GroundingBinding(V15Model):
    column: str
    surface: str = ""
    source_span: str = ""
    role: Literal["filter_constraint", "group_by", "select", "aggregation", "compare_axis"] = "filter_constraint"
    operator: str = "="
    value: Any = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class SchemaGrounding(V15Model):
    id: str
    tool_request_id: str
    tables: tuple[str, ...] = ()
    bindings: tuple[GroundingBinding, ...] = ()
    uncertainties: tuple[str, ...] = ()

    @field_validator("tables", "bindings", "uncertainties", mode="before")
    @classmethod
    def normalize_empty_collection(cls, value):
        if value in ({}, None):
            return ()
        if isinstance(value, str):
            return () if not value.strip() else (value,)
        return value


class RetrievalPlan(V15Model):
    tool_requests: tuple[ToolRequest, ...] = Field(min_length=1)


class PlannerGrounderOutput(V15Model):
    plan: RetrievalPlan
    schema_grounding: tuple[SchemaGrounding, ...]

    @model_validator(mode="after")
    def validate_references(self):
        request_ids = [item.id for item in self.plan.tool_requests]
        if len(request_ids) != len(set(request_ids)):
            raise ValueError("tool request ids must be unique")
        grounding_ids = [item.id for item in self.schema_grounding]
        if len(grounding_ids) != len(set(grounding_ids)):
            raise ValueError("grounding ids must be unique")
        unknown = [item.tool_request_id for item in self.schema_grounding if item.tool_request_id not in request_ids]
        if unknown:
            raise ValueError(f"schema grounding references unknown tool requests: {unknown}")
        return self


class NormalizationChange(V15Model):
    field: str
    before: Any = Field(alias="from")
    after: Any = Field(alias="to")
    type: str


class EvidenceSource(V15Model):
    type: Literal["database", "schema", "index", "documentation", "external"]
    tables: tuple[str, ...] = ()
    columns: tuple[str, ...] = ()
    references: tuple[str, ...] = ()


class EvidenceLineage(V15Model):
    tool_request_id: str
    grounding_id: str | None = None
    normalization_changes: tuple[NormalizationChange, ...] = ()


class EvidenceItem(V15Model):
    id: str
    round: int = Field(ge=1)
    tool_request_id: str
    tool: str
    kind: Literal["content_evidence", "schema_error_evidence", "tool_error_evidence", "empty_evidence"]
    status: str
    summary: str
    claims: tuple[str, ...] = ()
    source: EvidenceSource
    payload: dict[str, Any] = Field(default_factory=dict)
    lineage: EvidenceLineage


class RejectedEvidence(V15Model):
    evidence_id: str
    reason: str


class JudgeOutput(V15Model):
    enough: bool
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence: tuple[RejectedEvidence, ...] = ()
    missing_aspects: tuple[str, ...] = ()
    stop_reason: str = ""

    @field_validator("accepted_evidence_ids", "missing_aspects", mode="before")
    @classmethod
    def normalize_string_collections(cls, value):
        if value in ({}, None, ""):
            return ()
        if isinstance(value, str):
            return (value,)
        return value

    @field_validator("rejected_evidence", mode="before")
    @classmethod
    def normalize_rejected_evidence(cls, value):
        if value in ({}, None, ""):
            return ()
        if isinstance(value, str):
            value = [value]
        if isinstance(value, (list, tuple)):
            return [
                {"evidence_id": item, "reason": "Rejected by judge without a supplied reason."}
                if isinstance(item, str)
                else item
                for item in value
            ]
        return value


class ComposerOutput(V15Model):
    answer: str
    used_evidence_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: Literal["low", "medium", "high"]
    needs_clarification: bool = False
    clarification_question: str = ""

    @field_validator("used_evidence_ids", "limitations", mode="before")
    @classmethod
    def normalize_string_collections(cls, value):
        if value in ({}, None, ""):
            return ()
        if isinstance(value, str):
            return (value,)
        return value


class WorkflowResult(V15Model):
    request_id: str
    question: str
    terminal: Literal["answer", "insufficient", "clarification", "error"]
    answer: ComposerOutput
    evidence: tuple[EvidenceItem, ...]
    judge: JudgeOutput
    rounds: int
    tool_calls: int
    stop_reason: str
    trace: dict[str, Any] = Field(default_factory=dict)
