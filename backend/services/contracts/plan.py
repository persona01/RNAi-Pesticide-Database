from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import ContractModel, fingerprint


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    task_type: str


class FilterSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    column: str
    operator: str
    value: Any = None
    source_candidate_id: str | None = None


class AggregationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    function: str
    column: str = "*"
    alias: str | None = None
    distinct_column: str | None = None


class OrderSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    column: str
    direction: Literal["ASC", "DESC"] = "ASC"


class DataQueryInput(StrictInput):
    tables: tuple[str, ...] = Field(min_length=1)
    filters: tuple[FilterSpec, ...] = ()
    select: tuple[str, ...]
    group_by: tuple[str, ...] = ()
    aggregations: tuple[AggregationSpec, ...] = ()
    order_by: tuple[OrderSpec, ...] = ()
    limit: int = Field(default=50, ge=1, le=500)
    distinct: bool = False


class DataAggregateInput(DataQueryInput):
    aggregations: tuple[AggregationSpec, ...] = Field(min_length=1)


class DataCompareInput(DataQueryInput):
    compare_contract: dict[str, Any]


class SchemaLookupInput(StrictInput):
    tables: tuple[str, ...] = ()


class AnswerInput(StrictInput):
    text: str


class ClarifyInput(StrictInput):
    message: str
    options: tuple[dict[str, str], ...] = ()


class SummarizeInput(StrictInput):
    text: str


class OpenTableInput(StrictInput):
    routes: tuple[str, ...] = Field(min_length=1)


class SubplanBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    subplan_id: str
    question: str
    dependency: Literal[
        "independent",
        "shared_scope",
        "result_dependent",
        "comparison_dependent",
        "postprocess_dependent",
        "clarification_dependent",
    ]
    depends_on: tuple[str, ...]
    intent: Literal["list", "lookup", "count", "rank", "distribution", "compare", "explain", "navigate", "clarify"]


class QuerySubplan(SubplanBase):
    tool: Literal["data.query_records"]
    input: DataQueryInput

    @model_validator(mode="after")
    def validate_intent_shape(self):
        if self.intent not in {"list", "lookup"}:
            raise ValueError("data.query_records requires list or lookup intent")
        if not self.input.select:
            raise ValueError("data.query_records requires input.select")
        return self


class AggregateSubplan(SubplanBase):
    tool: Literal["data.aggregate_records"]
    input: DataAggregateInput

    @model_validator(mode="after")
    def validate_intent_shape(self):
        if self.intent not in {"count", "rank", "distribution"}:
            raise ValueError("data.aggregate_records requires count, rank, or distribution intent")
        if self.intent in {"rank", "distribution"} and not self.input.group_by:
            raise ValueError(f"{self.intent} requires input.group_by")
        if self.intent == "rank" and not self.input.order_by:
            raise ValueError("rank requires input.order_by")
        return self


class CompareSubplan(SubplanBase):
    tool: Literal["data.compare_records"]
    intent: Literal["compare"]
    input: DataCompareInput


class SchemaSubplan(SubplanBase):
    tool: Literal["data.lookup_schema"]
    input: SchemaLookupInput


class AnswerSubplan(SubplanBase):
    tool: Literal["assistant.answer_concept"]
    intent: Literal["explain"]
    input: AnswerInput


class ClarifySubplan(SubplanBase):
    tool: Literal["assistant.clarify"]
    intent: Literal["clarify"]
    input: ClarifyInput


class SummarizeSubplan(SubplanBase):
    tool: Literal["assistant.summarize_results"]
    intent: Literal["explain"]
    input: SummarizeInput


class OpenTableSubplan(SubplanBase):
    tool: Literal["ui.open_table"]
    intent: Literal["navigate"]
    input: OpenTableInput


SubplanProposal = Annotated[
    Union[
        QuerySubplan,
        AggregateSubplan,
        CompareSubplan,
        SchemaSubplan,
        AnswerSubplan,
        ClarifySubplan,
        SummarizeSubplan,
        OpenTableSubplan,
    ],
    Field(discriminator="tool"),
]


class PlanProposal(ContractModel):
    plan_type: Literal["single", "multi"]
    goal: str
    shared_scope: dict[str, Any]
    subplans: tuple[SubplanProposal, ...] = Field(min_length=1)
    merge_plan: dict[str, Any]

    @model_validator(mode="after")
    def validate_plan_count(self):
        if self.plan_type == "single" and len(self.subplans) != 1:
            raise ValueError("single plan requires exactly one subplan")
        if self.plan_type == "multi" and len(self.subplans) < 2:
            raise ValueError("multi plan requires at least two subplans")
        ids = [item.subplan_id for item in self.subplans]
        if len(ids) != len(set(ids)):
            raise ValueError("subplan_id values must be unique")
        known: set[str] = set()
        for item in self.subplans:
            if any(dep not in known for dep in item.depends_on):
                raise ValueError(f"{item.subplan_id} has an unknown or forward dependency")
            known.add(item.subplan_id)
        return self


class ValidationProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    guard: Literal["plan_posthoc_guard"]
    trusted_slot_coverage: float = Field(ge=0.0, le=1.0)
    trusted_filter_fingerprints: tuple[str, ...] = ()
    contract_fingerprint: str


class ValidatedPlan(ContractModel):
    subplan: SubplanProposal
    validation: ValidationProvenance

    @classmethod
    def from_subplan(
        cls,
        *,
        request_id: str,
        subplan: SubplanProposal,
        trusted_slot_coverage: float,
        trusted_filters: list[dict[str, Any]],
    ) -> "ValidatedPlan":
        plan_fingerprint = fingerprint(subplan)
        provenance = ValidationProvenance(
            guard="plan_posthoc_guard",
            trusted_slot_coverage=trusted_slot_coverage,
            trusted_filter_fingerprints=tuple(fingerprint(item) for item in trusted_filters),
            contract_fingerprint=plan_fingerprint,
        )
        return cls(contract_version="2.0", request_id=request_id, subplan=subplan, validation=provenance)
