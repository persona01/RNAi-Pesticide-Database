from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator


class V16Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ValueFromEvidence(V16Model):
    evidence_id: str
    path: str
    cardinality: Literal["one", "many"] = "one"

FilterOperator = Literal["eq", "ne", "in", "gt", "gte", "lt", "lte"]
FILTER_OPERATORS: tuple[str, ...] = get_args(FilterOperator)


class ScopeFilter(V16Model):
    field_concept: str
    operator: FilterOperator
    value: Any = None
    value_origin: str | None = None
    value_from_evidence: ValueFromEvidence | None = None
    value_match_mode: Literal["canonical", "exact_set"] = "canonical"

    @model_validator(mode="after")
    def operator_value_cardinality_matches(self):
        reference_cardinality = (
            self.value_from_evidence.cardinality
            if self.value_from_evidence is not None
            else None
        )
        value_is_many = isinstance(self.value, (list, tuple, set, frozenset))
        if self.operator == "in":
            if self.value_from_evidence is None and not value_is_many:
                raise ValueError("in requires a collection value")
            if reference_cardinality not in (None, "many"):
                raise ValueError("in requires a collection reference")
        elif value_is_many or reference_cardinality == "many":
            raise ValueError("scalar operator cannot consume a collection")
        return self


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


class PaginatedParams(BaseParams):
    offset: int = Field(default=0, ge=0, le=10000)


class RowsParams(PaginatedParams):
    field_concepts: tuple[str, ...] = ()


class SingleFieldParams(BaseParams):
    field_concept: str


class GroupedTopValuesParams(V16Model):
    table_group: str = "all_rnai_tables"
    scope: tuple[ScopeFilter, ...] = ()
    group_field_concept: str
    rank_field_concept: str
    group_limit: int = Field(default=5, ge=1, le=200)
    rank_limit: int = Field(default=5, ge=1, le=200)

    @field_validator("scope", mode="before")
    @classmethod
    def scope_must_be_list(cls, value):
        if value in (None, ()):
            return ()
        if isinstance(value, dict):
            return [value]
        return value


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


class TextSearchParams(PaginatedParams):
    field_concept: str | None = None
    field_concepts: tuple[str, ...] = ()
    query: str

    @model_validator(mode="after")
    def one_field_representation_required(self):
        if bool(self.field_concept) == bool(self.field_concepts):
            raise ValueError("provide either field_concept or field_concepts")
        return self

    @property
    def search_fields(self) -> tuple[str, ...]:
        return self.field_concepts or ((self.field_concept,) if self.field_concept else ())


class PairParams(BaseParams):
    field_concepts: tuple[str, str]


class TupleParams(BaseParams):
    field_concepts: tuple[str, ...] = Field(min_length=3)


class PresenceSummaryParams(BaseParams):
    field_concepts: tuple[str, ...] = Field(min_length=2)


class CompareCountParams(V16Model):
    table_group: str = "all_rnai_tables"
    scopes: tuple[tuple[ScopeFilter, ...], tuple[ScopeFilter, ...]]
    limit: int = Field(default=20, ge=1, le=200)

class CompareDistributionParams(CompareCountParams):
    field_concept: str


class EffectParams(BaseParams):
    effect_fields: tuple[str, ...] = Field(min_length=1)


class ExplainMark(V16Model):
    id: str = ""
    span: str
    reason_code: str
    confidence: Literal["low", "medium", "high"] = "medium"
    clause_index: int = 0


class ExplainDetection(V16Model):
    requested: bool = False
    marks: tuple[ExplainMark, ...] = ()
    reason_codes: tuple[str, ...] = ()


class ExplanationFrame(V16Model):
    requested: bool = False
    marks: tuple[ExplainMark, ...] = ()
    task_ids: tuple[str, ...] = ()
    mark_task_links: tuple[dict[str, Any], ...] = ()
    uncovered_question_parts: tuple[str, ...] = ()
    assembly_notes: tuple[str, ...] = ()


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
    "grouped_top_values": GroupedTopValuesParams,
    "field_pair_counts": PairParams,
    "field_tuple_counts": TupleParams,
    "field_tuple_distribution": TupleParams,
    "field_presence_summary": PresenceSummaryParams,
    "compare_count_between_scopes": CompareCountParams,
    "compare_distribution_between_scopes": CompareDistributionParams,
    "effect_numeric_extract": EffectParams,
}

AnswerRequirementKind = Literal[
    "count",
    "record_set",
    "field_values",
    "distribution",
    "ranking",
    "comparison",
    "canonical_mapping",
    "boundary_response",
]
class RequirementScope(V16Model):
    """User-visible answer scope; it never carries execution references."""

    field_concept: str
    operator: FilterOperator
    value: Any = None

    @model_validator(mode="after")
    def operator_value_cardinality_matches(self):
        value_is_many = isinstance(self.value, (list, tuple, set, frozenset))
        if self.operator == "in" and not value_is_many:
            raise ValueError("in requires a collection value")
        if self.operator != "in" and value_is_many:
            raise ValueError("scalar operator cannot consume a collection")
        return self


class AnswerRequirement(V16Model):
    kind: AnswerRequirementKind
    field_concepts: tuple[str, ...] = ()
    field_domains: tuple[str, ...] = ()
    scope: tuple[RequirementScope, ...] = ()
    scope_groups: tuple[tuple[RequirementScope, ...], ...] = ()
    source_sets: tuple[str, ...] = ()
    source_clause: str = ""


class TaskRequirementContract(V16Model):
    version: Literal["4"] = "4"
    answer_requirements: tuple[AnswerRequirement, ...] = ()


class Task(V16Model):
    id: str
    question: str
    goal: str
    depends_on: tuple[str, ...] = ()
    requirements: TaskRequirementContract = Field(default_factory=TaskRequirementContract)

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


class ExecutableIntent(V16Model):
    """Atomic compiler output: executable call plus the semantics it must satisfy."""

    version: Literal["3"] = "3"
    call: ToolCall
    provenance: "SemanticProvenance"

    @model_validator(mode="after")
    def task_ownership_is_consistent(self):
        if self.call.task_id != self.provenance.task_id:
            raise ValueError("call and provenance must belong to the same task")
        return self


SemanticOperation = Literal[
    "ground_entity", "ground_gene", "ground_enum", "ground_reference",
    "entity_rows", "filtered_rows", "text", "count", "field_count",
    "presence_count", "distinct", "rank", "distribution", "group_rank",
    "pair", "presence_summary", "tuple_count", "tuple_distribution",
    "compare_count", "compare_distribution", "effect",
]

class SemanticProvenance(V16Model):
    """Compiler-owned explanation of how semantic intent became executable parameters."""

    version: Literal["1"] = "1"
    task_id: str
    operation: SemanticOperation
    field_scope_mode: Literal["explicit", "semantic_domain", "operation_only"]
    requested_concepts: tuple[str, ...] = ()
    requested_domains: tuple[str, ...] = ()
    resolved_fields: tuple[str, ...] = ()
    effective_scope: tuple[ScopeFilter, ...] = ()
    effective_scopes: tuple[tuple[ScopeFilter, ...], ...] = ()
    table_group: str = "all_rnai_tables"


class ToolIntent(V16Model):
    id: str
    task_id: str
    tool: str
    argument_intent: dict[str, Any] = Field(default_factory=dict)


class PlannerOutput(V16Model):
    tasks: tuple[Task, ...]
    tool_intents: tuple[ToolIntent, ...] = ()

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
    "duplicate_tool_call", "dependency_not_ready",
    "dependency_empty_result", "dependency_failed_source", "dependency_rejected_source",
]


class GateResult(V16Model):
    tool_call_id: str
    allowed: bool
    decision: Literal["allow", "repairable", "hard_reject"] = "allow"
    reason_code: GateReason | None = None
    offending_path: str = ""
    normalized_call: ToolCall | None = None

    @model_validator(mode="before")
    @classmethod
    def derive_decision(cls, value):
        if not isinstance(value, dict) or "decision" in value:
            return value
        normalized = dict(value)
        normalized["decision"] = "allow" if normalized.get("allowed") else "repairable"
        return normalized


EvidenceKind = Literal[
    "content_evidence", "empty_evidence", "gate_rejected_evidence", "tool_error_evidence"
]
EvidenceRole = Literal[
    "binding_evidence",
    "answer_evidence",
    "binding_and_answer_evidence",
    "rejected_evidence",
]


def role_supports_answer(role: str) -> bool:
    return role in {"answer_evidence", "binding_and_answer_evidence"}


def role_supports_binding(role: str) -> bool:
    return role in {"binding_evidence", "binding_and_answer_evidence"}


class EvidenceLineage(V16Model):
    task_id: str
    tool_call_id: str
    source_evidence_ids: tuple[str, ...] = ()
    semantic_provenance: SemanticProvenance | None = None


class EvidenceCoverage(V16Model):
    executed_tables: tuple[str, ...] = ()


class PageFacts(V16Model):
    row_count: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    total_count: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
    offset: int = Field(ge=0, le=10000)
    has_more: bool
    is_truncated: bool


class TextMatchRow(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    id: str
    matched_field: str
    matched_text: str
    source_table: str


class PageRowsFacts(PageFacts):
    rows: tuple[dict[str, Any], ...] = ()

    @model_validator(mode="after")
    def validate_page_consistency(self):
        if self.row_count != self.returned_count:
            raise ValueError("row_count must equal returned_count")
        if self.returned_count != len(self.rows):
            raise ValueError("returned_count must equal len(rows)")
        if (
            (self.offset < self.total_count and self.offset + self.returned_count > self.total_count)
            or (self.offset >= self.total_count and self.returned_count > 0)
        ):
            raise ValueError("page exceeds total_count")
        expected_has_more = self.offset + self.returned_count < self.total_count
        if self.has_more != expected_has_more:
            raise ValueError("has_more is inconsistent with page counts")
        if self.is_truncated != (self.offset > 0 or self.has_more):
            raise ValueError("is_truncated is inconsistent with page counts")
        return self


class TextSearchFacts(PageRowsFacts):
    rows: tuple[TextMatchRow, ...] = ()


TOOL_FACT_MODELS: dict[str, type[BaseModel]] = {
    "rows_by_entity": PageRowsFacts,
    "rows_by_filters": PageRowsFacts,
    "text_field_search": TextSearchFacts,
}


def validate_tool_facts(tool: str, facts: dict[str, Any]) -> dict[str, Any]:
    model = TOOL_FACT_MODELS.get(tool)
    if model is None:
        return facts
    return model.model_validate(facts).model_dump(mode="json")


class EvidenceItem(V16Model):
    """Immutable result of one execution attempt.

    Task-specific acceptance and requirement coverage belong to EvidenceUse,
    which is derived from the Judge decision.  Keeping those decisions off this
    object prevents a later stage from rewriting evidence produced by Executor.
    """

    id: str
    round: int = Field(ge=0)
    origin: Literal["executed", "restored"] = "executed"
    kind: EvidenceKind
    evidence_role: EvidenceRole = "answer_evidence"
    status: Literal["ok", "empty", "page_out_of_range", "rejected", "failed"]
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

    @property
    def is_valid(self) -> bool:
        return (
            self.kind not in {"gate_rejected_evidence", "tool_error_evidence"}
            and self.status not in {"rejected", "failed"}
            and self.evidence_role != "rejected_evidence"
        )


class EvidenceUse(V16Model):
    """How one immutable EvidenceItem may be used for one task."""

    evidence_id: str
    task_id: str
    role: Literal["binding", "answer", "enrichment"]
    disposition: Literal[
        "candidate",
        "accepted",
        "invalid",
        "rejected",
    ] = "candidate"
    reason_codes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def binding_is_never_answer_acceptance(self):
        if self.role == "binding" and self.disposition == "accepted":
            raise ValueError("binding evidence cannot be accepted as answer evidence")
        return self


FactKind = Literal[
    "total_count",
    "returned_count",
    "row",
    "rank_item",
    "distribution_item",
    "effect_value",
    "dose_value",
    "canonical_value",
    "derived_group_count",
    "text_match",
]


class FactAtom(V16Model):
    """Smallest claim-citable fact exposed to Composer."""

    id: str
    evidence_id: str
    task_id: str
    kind: FactKind
    value: Any
    field_concept: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnswerPacket(V16Model):
    """Composer's only factual input for one response."""

    version: Literal["3"] = "3"
    question: str
    tasks: tuple[dict[str, Any], ...]
    uses: tuple[EvidenceUse, ...]
    facts: tuple[FactAtom, ...]
    limitations: tuple[str, ...] = ()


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

    @computed_field
    @property
    def used_evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(eid for claim in self.claims for eid in claim.evidence_ids))


class FollowupProposal(V16Model):
    question: str
    rationale: str = ""
    source_evidence_ids: tuple[str, ...] = ()


class FollowupOutput(V16Model):
    followups: tuple[FollowupProposal, ...] = ()


class StageTimings(V16Model):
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
    explain_detection: ExplainDetection = Field(default_factory=ExplainDetection)
    explanation_frame: ExplanationFrame | None = None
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
    evidence_checkpoints: tuple[dict[str, Any], ...] = ()
    requirement_contract_fingerprint: str = ""
    pending_followups: tuple[dict[str, Any], ...] = ()

class UserConstraints(V16Model):
    no_database: bool = False


class WorkflowFailure(V16Model):
    stage: Literal["planner", "gate", "tool", "judge", "derive", "composer", "capacity"]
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
    terminal: Literal["answer", "insufficient", "error"]
    tasks: tuple[Task, ...]
    explain_detection: ExplainDetection = Field(default_factory=ExplainDetection)
    explanation_frame: ExplanationFrame | None = None
    compiled_tool_calls: tuple[ToolCall, ...]
    evidence: tuple[EvidenceItem, ...]
    judge: JudgeOutput
    answer: ComposerOutput
    followup_questions: tuple[str, ...] = ()
    answer_packet: AnswerPacket | None = None
    rounds: tuple[RoundTrace, ...]
    timings: StageTimings
    stop_reason: str
    session_state: SessionState
    failure: WorkflowFailure | None = None


class StageContractError(ValueError):
    def __init__(self, stage: str, message: str, raw_output: dict[str, Any]):
        super().__init__(message)
        self.stage = stage
        self.raw_output = raw_output
