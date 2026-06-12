from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, computed_field, field_validator, model_validator


class V16Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FieldRef(V16Model):
    field_concept: str


class TableGroupRef(V16Model):
    table_group: str


class ValueFromEvidence(V16Model):
    evidence_id: str
    path: str
    limit: int = Field(default=10, ge=1, le=50)


class ScopeFilter(V16Model):
    field_concept: str
    operator: Literal["eq", "ne", "in", "gt", "gte", "lt", "lte"]
    value: Any = None
    value_origin: str | None = None
    value_from_evidence: ValueFromEvidence | None = None


class BaseParams(V16Model):
    table_group: str = "all_rnai_tables"
    scope: tuple[ScopeFilter, ...] = ()
    limit: int = Field(default=20, ge=1, le=200)

    @field_validator("scope", mode="before")
    @classmethod
    def scope_must_be_list(cls, value):
        if value in (None, ()):
            return ()
        if isinstance(value, dict):
            return [value]
        return value


class ValueSearchParams(BaseParams):
    field_concept: str
    query: str


class RowsParams(BaseParams):
    field_concepts: tuple[str, ...] = ()


class SingleFieldParams(BaseParams):
    field_concept: str


class CountByFieldValueParams(BaseParams):
    field_concept: str
    value: str | int | float | bool | None = None
    value_origin: str | None = None
    value_from_evidence: ValueFromEvidence | None = None

    @model_validator(mode="after")
    def value_or_reference_required(self):
        if self.value is None and self.value_from_evidence is None:
            raise ValueError("value or value_from_evidence is required")
        return self


class TextSearchParams(BaseParams):
    field_concept: str
    query: str


class PairParams(BaseParams):
    field_concepts: tuple[str, str]


class PresenceParams(BaseParams):
    field_concepts: tuple[str, ...] = Field(min_length=1)


class CompareCountParams(V16Model):
    table_group: str = "all_rnai_tables"
    scopes: tuple[tuple[ScopeFilter, ...], tuple[ScopeFilter, ...]]
    limit: int = Field(default=20, ge=1, le=200)


class CompareDistributionParams(CompareCountParams):
    field_concept: str


class EffectParams(BaseParams):
    effect_fields: tuple[str, ...] = Field(min_length=1)


TOOL_PARAM_MODELS = {
    "entity_value_search": ValueSearchParams,
    "gene_value_search": ValueSearchParams,
    "enum_value_search": ValueSearchParams,
    "reference_value_search": ValueSearchParams,
    "rows_by_entity": RowsParams,
    "rows_by_filters": RowsParams,
    "text_field_search": TextSearchParams,
    "count_records": BaseParams,
    "count_by_field_value": CountByFieldValueParams,
    "count_non_empty_field": SingleFieldParams,
    "count_distinct_values": SingleFieldParams,
    "top_values": SingleFieldParams,
    "value_distribution": SingleFieldParams,
    "field_pair_counts": PairParams,
    "field_presence_summary": PresenceParams,
    "compare_count_between_scopes": CompareCountParams,
    "compare_distribution_between_scopes": CompareDistributionParams,
    "effect_numeric_extract": EffectParams,
}

ToolParams = Annotated[
    Union[
        ValueSearchParams, RowsParams, SingleFieldParams, CountByFieldValueParams, TextSearchParams, PairParams,
        PresenceParams, CompareCountParams, CompareDistributionParams, EffectParams, BaseParams,
    ],
    Field(union_mode="left_to_right"),
]


class Task(V16Model):
    id: str
    question: str
    goal: str
    depends_on: tuple[str, ...] = ()


class ToolCall(V16Model):
    id: str
    task_id: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)

    def validated_params(self) -> BaseModel:
        model = TOOL_PARAM_MODELS.get(self.tool)
        if model is None:
            raise ValueError(f"invalid tool: {self.tool}")
        return model.model_validate(self.params)


class ToolIntent(V16Model):
    id: str
    task_id: str
    tool: str
    argument_intent: dict[str, Any] = Field(default_factory=dict)


class Clarification(V16Model):
    needed: bool = False
    question: str = ""
    reason_code: str = ""


class RouteResolution(V16Model):
    resolved_route: Literal["answer", "evidence", "mixed", "clarify"]
    answer_parts: tuple[str, ...] = ()
    evidence_parts: tuple[str, ...] = ()
    clarification_question: str = ""
    reason: str = ""


class PlannerOutput(V16Model):
    tasks: tuple[Task, ...]
    tool_intents: tuple[ToolIntent, ...] = ()
    clarification: Clarification = Field(default_factory=Clarification)

    @model_validator(mode="after")
    def validate_refs(self):
        task_ids = [item.id for item in self.tasks]
        intent_ids = [item.id for item in self.tool_intents]
        if len(task_ids) != len(set(task_ids)) or len(intent_ids) != len(set(intent_ids)):
            raise ValueError("task and tool-intent ids must be unique")
        if any(item.task_id not in set(task_ids) for item in self.tool_intents):
            raise ValueError("tool intent references unknown task")
        return self


GateReason = Literal[
    "invalid_tool", "invalid_tool_shape", "invalid_field_concept", "invalid_table_group", "invalid_scope_shape",
    "invalid_operator", "invalid_field_role", "missing_value_origin", "limit_out_of_range",
    "text_search_not_allowed", "duplicate_tool_call", "dependency_not_ready",
]


class GateResult(V16Model):
    tool_call_id: str
    allowed: bool
    reason_code: GateReason | None = None
    offending_path: str = ""
    normalized_call: ToolCall | None = None


EvidenceKind = Literal[
    "content_evidence", "empty_evidence", "gate_rejected_evidence", "tool_error_evidence"
]
EvidenceRole = Literal["binding_evidence", "answer_evidence", "rejected_evidence"]


class EvidenceLineage(V16Model):
    task_id: str
    tool_call_id: str
    source_evidence_ids: tuple[str, ...] = ()


class EvidenceCoverage(V16Model):
    executed_tables: tuple[str, ...] = ()


class EvidenceItem(V16Model):
    id: str
    round: int = Field(ge=0)
    kind: EvidenceKind
    evidence_role: EvidenceRole = "answer_evidence"
    status: Literal["ok", "empty", "rejected", "failed"]
    tool: str
    source_params: dict[str, Any] = Field(default_factory=dict)
    summary: str
    facts: dict[str, Any] = Field(default_factory=dict)
    coverage: EvidenceCoverage = Field(default_factory=EvidenceCoverage)
    lineage: EvidenceLineage
    reason_code: str = ""
    elapsed_ms: float = 0.0

    @property
    def task_id(self) -> str:
        return self.lineage.task_id

    @property
    def tool_call_id(self) -> str:
        return self.lineage.tool_call_id

    @property
    def executed_tables(self) -> tuple[str, ...]:
        return self.coverage.executed_tables


JudgeReason = Literal[
    "wrong_question_part", "empty_not_sufficient", "scope_mismatch", "field_mismatch",
    "too_weak", "needs_value_normalization", "needs_text_evidence",
    "insufficient_coverage", "contradictory_evidence",
]


class RejectedEvidence(V16Model):
    evidence_id: str
    reason_code: JudgeReason


class TaskJudgement(V16Model):
    task_id: str
    enough: bool
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence: tuple[RejectedEvidence, ...] = ()
    missing_question_parts: tuple[str, ...] = ()


class JudgeOutput(V16Model):
    tasks: tuple[TaskJudgement, ...]
    uncovered_question_parts: tuple[str, ...] = ()

    @property
    def accepted_evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(eid for task in self.tasks for eid in task.accepted_evidence_ids))


class ClaimCitation(V16Model):
    claim: str
    evidence_ids: tuple[str, ...] = Field(min_length=1)


class ComposerOutput(V16Model):
    answer: str
    claims: tuple[ClaimCitation, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: Literal["low", "medium", "high"]
    needs_clarification: bool = False
    clarification_question: str = ""

    @computed_field
    @property
    def used_evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(eid for claim in self.claims for eid in claim.evidence_ids))


class EvidenceBundle(V16Model):
    tasks: dict[str, tuple[dict[str, Any], ...]]
    coverage: dict[str, tuple[str, ...]]
    limitations: tuple[str, ...] = ()


class StageTimings(V16Model):
    route_ms: float = 0.0
    planner_ms: float = 0.0
    gate_ms: float = 0.0
    tool_ms: float = 0.0
    judge_ms: float = 0.0
    derive_ms: float = 0.0
    composer_ms: float = 0.0
    total_ms: float = 0.0
    planner_input_chars: int = 0
    judge_input_chars: int = 0
    composer_input_chars: int = 0
    planner_input_est_tokens: int = 0
    judge_input_est_tokens: int = 0
    composer_input_est_tokens: int = 0
    catalog_input_chars: int = 0
    evidence_input_chars: int = 0
    session_input_chars: int = 0
    llm_queue_wait_ms: float = 0.0
    llm_provider_ms: float = 0.0
    llm_input_chars: int = 0
    llm_output_chars: int = 0


class RoundTrace(V16Model):
    round: int
    planner_raw: dict[str, Any] = Field(default_factory=dict)
    planner_output: dict[str, Any] = Field(default_factory=dict)
    tool_intents: tuple[dict[str, Any], ...] = ()
    compiled_tool_calls: tuple[dict[str, Any], ...] = ()
    compiler_results: tuple[dict[str, Any], ...] = ()
    gate_results: tuple[GateResult, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    judge_raw: dict[str, Any] = Field(default_factory=dict)
    judge_output: dict[str, Any] = Field(default_factory=dict)
    planner_ms: float = 0.0
    tool_ms: float = 0.0
    judge_ms: float = 0.0
    planner_input_chars: int = 0
    judge_input_chars: int = 0
    deferred_intents_count: int = 0
    db_tool_soft_limit_warnings: tuple[dict[str, Any], ...] = ()
    tool_path_warnings: tuple[dict[str, Any], ...] = ()


class SessionState(V16Model):
    session_id: str = ""
    next_evidence_number: int = 1
    last_question: str = ""
    tasks: tuple[Task, ...] = ()
    accepted_evidence_summaries: tuple[dict[str, Any], ...] = ()
    answer_claims: tuple[ClaimCitation, ...] = ()
    canonical_values: tuple[str, ...] = ()
    ranked_values: tuple[str, ...] = ()
    reference_context: tuple[dict[str, Any], ...] = ()


class UserConstraints(V16Model):
    no_database: bool = False
    no_navigation: bool = True
    use_existing_evidence_only: bool = False


class WorkflowFailure(V16Model):
    stage: Literal["route", "planner", "gate", "tool", "judge", "derive", "composer", "capacity"]
    code: str
    message: str
    pipeline: str = "evidence_v16"
    round: int = 0
    compiled_tool_calls: tuple[dict[str, Any], ...] = ()
    gate_results: tuple[dict[str, Any], ...] = ()
    evidence_ids: tuple[str, ...] = ()
    known_evidence_ids: tuple[str, ...] = ()
    judge_accepted_ids: tuple[str, ...] = ()
    task_ids: tuple[str, ...] = ()
    round_trace: tuple[dict[str, Any], ...] = ()
    raw_output_sanitized: dict[str, Any] = Field(default_factory=dict)
    raw_output: dict[str, Any] = Field(default_factory=dict)


class WorkflowResult(V16Model):
    request_id: str
    question: str
    terminal: Literal["answer", "insufficient", "clarification", "error"]
    tasks: tuple[Task, ...]
    compiled_tool_calls: tuple[ToolCall, ...]
    evidence: tuple[EvidenceItem, ...]
    judge: JudgeOutput
    answer: ComposerOutput
    bundle: EvidenceBundle | None = None
    rounds: tuple[RoundTrace, ...]
    timings: StageTimings
    stop_reason: str
    session_state: SessionState
    failure: WorkflowFailure | None = None


JUDGE_ADAPTER = TypeAdapter(JudgeOutput)


class StageContractError(ValueError):
    def __init__(self, stage: str, message: str, raw_output: dict[str, Any]):
        super().__init__(message)
        self.stage = stage
        self.raw_output = raw_output
