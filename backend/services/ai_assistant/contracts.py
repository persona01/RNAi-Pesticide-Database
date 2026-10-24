from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from services.workbench.contracts import ReportDraft, WorkbenchToolFacts


class AssistantModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ValueFromEvidence(AssistantModel):
    evidence_id: str
    path: str
    cardinality: Literal["one", "many"] = "one"

FilterOperator = Literal["eq", "ne", "in", "gt", "gte", "lt", "lte"]
FILTER_OPERATORS: tuple[str, ...] = get_args(FilterOperator)


class ScopeFilter(AssistantModel):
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


class BaseParams(AssistantModel):
    table_group: str = "all_rnai_tables"
    scope: tuple[ScopeFilter, ...] = ()
    limit: int = Field(default=20, ge=1)

    @field_validator("scope", mode="before")
    @classmethod
    def scope_must_be_list(cls, value):
        if value in (None, ()):
            return ()
        if isinstance(value, dict):
            return [value]
        return value


class GraphAnchorRef(AssistantModel):
    object_type: Literal["document", "paper_entry", "evidence_variant", "database_record", "gene", "taxon", "outcome"]
    object_id: str = Field(min_length=1, max_length=512)


class GraphEvidenceParams(AssistantModel):
    """Public graph arguments; authorization and research state are server owned."""

    table_group: Literal["all_rnai_tables"] = "all_rnai_tables"
    anchor_refs: tuple[GraphAnchorRef, ...] = Field(min_length=1)
    anchor_operator: Literal["all", "any"] = "all"
    target_type: Literal["evidence_variant", "condition", "outcome", "source", "database_record"]
    path_template_id: Literal[
        "entry_to_variants_v1", "gene_to_variants_v1", "variant_to_context_v1",
        "variant_to_sources_v1", "variant_to_records_v1",
    ]
    scope: tuple[ScopeFilter, ...] = ()
    limit: int = Field(default=20, ge=1)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_registered_path(self):
        # Lazy imports avoid a cycle: B's query contract reuses ScopeFilter.
        from services.data_association.planner import FixedQueryPlanner
        FixedQueryPlanner().plan(self.query_intent("validation", "assistant:validation"))
        return self

    def query_intent(self, intent_id: str, run_id: str):
        from services.data_association.contracts import EvidenceQueryIntent
        return EvidenceQueryIntent.model_validate({
            **self.model_dump(mode="json", exclude={"table_group"}),
            "intent_id": intent_id, "run_id": run_id, "strategy": "reseed",
            "requested_by": "assistant",
        })


class ValueSearchParams(BaseParams):
    field_concept: str
    query: str


class PaginatedParams(BaseParams):
    offset: int = Field(default=0, ge=0)


class RowsParams(PaginatedParams):
    field_concepts: tuple[str, ...] = ()


class SingleFieldParams(BaseParams):
    field_concept: str


class GroupedTopValuesParams(AssistantModel):
    table_group: str = "all_rnai_tables"
    scope: tuple[ScopeFilter, ...] = ()
    group_field_concept: str
    rank_field_concept: str
    group_limit: int = Field(default=5, ge=1)
    rank_limit: int = Field(default=5, ge=1)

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


class CompareCountParams(AssistantModel):
    table_group: str = "all_rnai_tables"
    # Any number of scope groups (>=1); comparison no longer requires exactly 2.
    scopes: tuple[tuple[ScopeFilter, ...], ...] = Field(min_length=1)
    limit: int = Field(default=20, ge=1)

class CompareDistributionParams(CompareCountParams):
    field_concept: str


class EffectParams(BaseParams):
    effect_fields: tuple[str, ...] = Field(min_length=1)


class ExplainMark(AssistantModel):
    id: str = ""
    span: str
    reason_code: str
    confidence: Literal["low", "medium", "high"] = "medium"
    clause_index: int = 0


class ExplainDetection(AssistantModel):
    requested: bool = False
    marks: tuple[ExplainMark, ...] = ()
    reason_codes: tuple[str, ...] = ()


class ExplanationFrame(AssistantModel):
    requested: bool = False
    marks: tuple[ExplainMark, ...] = ()
    task_ids: tuple[str, ...] = ()
    mark_task_links: tuple[dict[str, Any], ...] = ()
    uncovered_question_parts: tuple[str, ...] = ()
    assembly_notes: tuple[str, ...] = ()


TOOL_PARAM_MODELS = {
    "graph_evidence_query": GraphEvidenceParams,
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
class RequirementScope(AssistantModel):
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


class AnswerRequirement(AssistantModel):
    kind: AnswerRequirementKind
    field_concepts: tuple[str, ...] = ()
    field_domains: tuple[str, ...] = ()
    scope: tuple[RequirementScope, ...] = ()
    scope_groups: tuple[tuple[RequirementScope, ...], ...] = ()
    source_sets: tuple[str, ...] = ()
    source_clause: str = ""


class TaskRequirementContract(AssistantModel):
    version: Literal["4"] = "4"
    answer_requirements: tuple[AnswerRequirement, ...] = ()


class Task(AssistantModel):
    id: str
    question: str
    goal: str
    depends_on: tuple[str, ...] = ()
    requirements: TaskRequirementContract = Field(default_factory=TaskRequirementContract)

class ToolCall(AssistantModel):
    id: str
    task_id: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)

    def validated_params(self) -> BaseModel:
        model = TOOL_PARAM_MODELS.get(self.tool)
        if model is None:
            raise ValueError(f"invalid tool: {self.tool}")
        return model.model_validate(self.params)


class ExecutableIntent(AssistantModel):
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
    "compare_count", "compare_distribution", "effect", "graph_evidence",
]

class SemanticProvenance(AssistantModel):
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


class ToolIntent(AssistantModel):
    id: str
    task_id: str
    tool: str
    argument_intent: dict[str, Any] = Field(default_factory=dict)


class PlannerOutput(AssistantModel):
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
    "dependency_not_ready",
    "dependency_empty_result", "dependency_failed_source", "dependency_rejected_source",
]


class GateResult(AssistantModel):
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


class EvidenceLineage(AssistantModel):
    task_id: str
    tool_call_id: str
    source_evidence_ids: tuple[str, ...] = ()
    semantic_provenance: SemanticProvenance | None = None


class EvidenceCoverage(AssistantModel):
    executed_tables: tuple[str, ...] = ()


class PageFacts(AssistantModel):
    row_count: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    total_count: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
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

    @model_validator(mode="before")
    @classmethod
    def normalize_page_metadata(cls, value):
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        rows = normalized.get("rows") or ()

        def as_int(name, default):
            try:
                return int(normalized.get(name, default))
            except (TypeError, ValueError, OverflowError):
                return default

        offset = max(0, as_int("offset", 0))
        limit = max(1, as_int("limit", 20))
        returned_count = len(rows)
        total_count = max(
            0,
            as_int("total_count", offset + returned_count),
            offset + returned_count if returned_count else 0,
        )
        has_more = offset + returned_count < total_count
        normalized.update({
            "offset": offset,
            "limit": limit,
            "row_count": returned_count,
            "returned_count": returned_count,
            "total_count": total_count,
            "has_more": has_more,
            "is_truncated": offset > 0 or has_more,
        })
        return normalized


class TextSearchFacts(PageRowsFacts):
    rows: tuple[TextMatchRow, ...] = ()


TOOL_FACT_MODELS: dict[str, type[BaseModel]] = {
    "material_evidence_query": WorkbenchToolFacts,
    "sequence_similarity_search": WorkbenchToolFacts,
    "table_summary": WorkbenchToolFacts,
    "rows_by_entity": PageRowsFacts,
    "rows_by_filters": PageRowsFacts,
    "text_field_search": TextSearchFacts,
}


def validate_tool_facts(tool: str, facts: dict[str, Any]) -> dict[str, Any]:
    model = TOOL_FACT_MODELS.get(tool)
    if model is None:
        return facts
    return model.model_validate(facts).model_dump(mode="json")


class EvidenceItem(AssistantModel):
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

    @field_validator("facts", mode="after")
    @classmethod
    def freeze_graph_facts(cls, value, info):
        tool = info.data.get("tool")
        if tool in {"graph_evidence_query", "material_evidence_query", "sequence_similarity_search", "table_summary"}:
            from .graph_tools import freeze_json
            if tool != "graph_evidence_query" and info.data.get("status") in {"ok", "empty", "page_out_of_range"}:
                value = validate_tool_facts(tool, value)
            return freeze_json(value)
        return value

    @field_validator("source_params", mode="after")
    @classmethod
    def freeze_workbench_parameters(cls, value, info):
        if info.data.get("tool") in {"graph_evidence_query", "material_evidence_query", "sequence_similarity_search", "table_summary"}:
            from .graph_tools import freeze_json
            return freeze_json(value)
        return value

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


class EvidenceUse(AssistantModel):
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


class FactAtom(AssistantModel):
    """Smallest claim-citable fact exposed to Composer."""

    id: str
    evidence_id: str
    task_id: str
    kind: FactKind
    value: Any
    field_concept: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("value", "metadata", mode="after")
    @classmethod
    def freeze_fact_projection(cls, value):
        from .graph_tools import freeze_json
        return freeze_json(value)


class AnswerPacket(AssistantModel):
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


class RejectedEvidence(AssistantModel):
    evidence_id: str
    reason_code: JudgeReason


class TaskJudgement(AssistantModel):
    task_id: str
    enough: bool
    accepted_evidence_ids: tuple[str, ...] = ()
    rejected_evidence: tuple[RejectedEvidence, ...] = ()
    missing_question_parts: tuple[str, ...] = ()


class JudgeOutput(AssistantModel):
    tasks: tuple[TaskJudgement, ...]
    uncovered_question_parts: tuple[str, ...] = ()

    @property
    def accepted_evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(eid for task in self.tasks for eid in task.accepted_evidence_ids))


class ClaimCitation(AssistantModel):
    claim: str
    evidence_ids: tuple[str, ...] = Field(min_length=1)


class ComposerOutput(AssistantModel):
    answer: str
    claims: tuple[ClaimCitation, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: Literal["low", "medium", "high"]
    report: ReportDraft | None = None

    @computed_field
    @property
    def used_evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(eid for claim in self.claims for eid in claim.evidence_ids))


class FollowupProposal(AssistantModel):
    question: str
    rationale: str = ""
    source_evidence_ids: tuple[str, ...] = ()


class FollowupOutput(AssistantModel):
    followups: tuple[FollowupProposal, ...] = ()


class StageTimings(AssistantModel):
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


class RoundTrace(AssistantModel):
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


class SessionState(AssistantModel):
    session_id: str = ""
    next_evidence_number: int = 1
    last_question: str = ""
    tasks: tuple[Task, ...] = ()
    evidence_checkpoints: tuple[dict[str, Any], ...] = ()
    requirement_contract_fingerprint: str = ""
    pending_followups: tuple[dict[str, Any], ...] = ()

class UserConstraints(AssistantModel):
    no_database: bool = False


class WorkflowFailure(AssistantModel):
    stage: Literal["planner", "gate", "tool", "judge", "derive", "composer", "capacity"]
    code: str
    message: str
    pipeline: str = "evidence_assistant"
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


class WorkflowResult(AssistantModel):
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
