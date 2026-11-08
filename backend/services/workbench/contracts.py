"""Versioned workbench boundary shared by A (UI), B (runtime) and C (reports).

Only B may construct an AnalysisContext after ownership checks. Composer sees
ReportDraft and a public snapshot; it never supplies an evidence index or graph.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

SourceKind = Literal["reader", "database", "computation", "user_material"]
ClaimType = Literal["reported_result", "computed_relation", "hypothesis"]
ReportRunStatus = Literal["pending", "running", "completed", "failed", "cancelled", "interrupted"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Material(Contract):
    id: str = Field(min_length=1)
    kind: Literal["paper", "table", "text", "database_case", "experiment"]
    title: str = Field(default="")
    source: dict[str, JsonValue]
    content_hash: str = Field(min_length=1)
    normalized: dict[str, JsonValue] = Field(default_factory=dict)


class LocalRequest(Contract):
    id: str = Field(min_length=1)
    material_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class InputSnapshot(Contract):
    schema_version: Literal["ai-input-snapshot/1"] = "ai-input-snapshot/1"
    workspace_id: str = Field(min_length=1)
    report_id: str = Field(min_length=1)
    revision: int = Field(ge=0)
    question: str = Field(default="")
    materials: tuple[Material, ...] = Field(default=())
    requests: tuple[LocalRequest, ...] = Field(default=())
    prior_report_context: dict[str, JsonValue] = Field(default_factory=dict)
    created_at: str = ""

    @model_validator(mode="after")
    def check_selection(self):
        material_ids = [m.id for m in self.materials]
        request_ids = [r.id for r in self.requests]
        if len(set(material_ids)) != len(material_ids) or len(set(request_ids)) != len(request_ids):
            raise ValueError("snapshot contains duplicate input IDs")
        if any(r.material_id not in material_ids for r in self.requests):
            raise ValueError("snapshot request references unselected material")
        return self

    def planner_view(self) -> dict:
        """No owner, Reader authority, internal filenames or raw evidence."""
        result = {
            "workspace_id": self.workspace_id, "report_id": self.report_id,
            "question": self.question,
            "materials": [{"id": m.id, "kind": m.kind, "title": m.title,
                           "content_hash": m.content_hash} for m in self.materials],
            "requests": [r.model_dump(mode="json") for r in self.requests],
        }
        if self.prior_report_context:
            result["prior_report_context"] = self.prior_report_context
        return result


@dataclass(frozen=True)
class AnalysisContext:
    snapshot: InputSnapshot
    owner_session_id: str = field(repr=False)
    authorized_submission_ids: tuple[int, ...] = field(default=(), repr=False)
    material_reader: Callable[..., Any] | None = field(default=None, repr=False)

    def planner_view(self) -> dict:
        return self.snapshot.planner_view()


class ObjectRef(Contract):
    object_type: str = Field(min_length=1)
    object_id: str = Field(min_length=1)


class EvidenceRelation(Contract):
    """A relation supplied by a validated tool, never inferred by the renderer."""
    source: ObjectRef
    target: ObjectRef
    relation: str = Field(min_length=1)
    claim_type: ClaimType
    # Endpoint names the producing tool already knows. They label the two nodes
    # in the display graph; an edge exists only because the relation exists.
    source_label: str = ""
    target_label: str = ""


class PositiveBasis(Contract):
    status: Literal["confirmed", "literature_reported"]
    basis: str = Field(min_length=1)
    endpoint: str = Field(min_length=1)
    result: str = Field(min_length=1)
    confirmation_source: str = ""

    @model_validator(mode="after")
    def confirmed_needs_source(self):
        if self.status == "confirmed" and not self.confirmation_source.strip():
            raise ValueError("confirmed positive result requires a confirmation source")
        return self


class WorkbenchEvidenceRow(Contract):
    # IDs are assigned by the server; projection also supports content-based IDs.
    evidence_unit_id: str = ""
    source_kind: SourceKind
    material_ids: tuple[str, ...] = ()
    material_hashes: dict[str, str] = Field(default_factory=dict)
    source_locators: tuple[JsonValue, ...] = ()
    source_details: tuple[dict[str, JsonValue], ...] = ()
    conditions: tuple[JsonValue, ...] = ()
    limitations: tuple[str, ...] = ()
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    data: dict[str, JsonValue] = Field(default_factory=dict)
    subject_ref: ObjectRef | None = None
    relations: tuple[EvidenceRelation, ...] = ()
    positive_basis: PositiveBasis | None = None
    validation_status: str = "unverified"
    material_version: str = ""
    retrieved_at: str = ""

    @model_validator(mode="after")
    def preserve_evidence_kind(self):
        if self.positive_basis and self.source_kind not in {"reader", "database"}:
            raise ValueError("user input or computation cannot establish an experimental positive")
        if any(r.claim_type == "computed_relation" for r in self.relations) and self.source_kind != "computation":
            raise ValueError("computed relation requires computation provenance")
        if any(r.claim_type == "reported_result" for r in self.relations) and self.source_kind not in {"reader", "database"}:
            raise ValueError("reported experimental relation requires Reader/database provenance")
        return self


class WorkbenchToolFacts(Contract):
    rows: tuple[WorkbenchEvidenceRow, ...] = Field(default=())
    total_count: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    offset: int = Field(default=0, ge=0)
    has_more: bool = False
    warnings: tuple[str, ...] = ()
    parameters: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_page_metadata(cls, value):
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        rows = normalized.get("rows") or ()
        try:
            offset = max(0, int(normalized.get("offset", 0)))
        except (TypeError, ValueError):
            offset = 0
        try:
            total_count = max(0, int(normalized.get("total_count", 0)))
        except (TypeError, ValueError):
            total_count = offset + len(rows)
        if rows:
            total_count = max(total_count, offset + len(rows))
        normalized.update({
            "offset": offset,
            "total_count": total_count,
            "returned_count": len(rows),
            "has_more": offset + len(rows) < total_count,
        })
        return normalized


class Finding(Contract):
    # IDs are normalized by the report assembler; the model need not invent them.
    id: str = ""
    statement: str = Field(min_length=1)
    claim_type: ClaimType
    domains: tuple[Literal["target", "off_target", "delivery", "efficacy"], ...] = ()
    material_ids: tuple[str, ...] = ()
    request_ids: tuple[str, ...] = ()
    evidence_unit_ids: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()


class Overview(Contract):
    scope_summary: str
    conclusions: tuple[Finding, ...] = ()
    unresolved_questions: tuple[str, ...] = ()


class PositiveReference(Contract):
    id: str = ""
    title: str = ""
    evidence_unit_ids: tuple[str, ...] = ()
    material_ids: tuple[str, ...] = ()
    comparable_aspects: tuple[str, ...] = ()
    key_differences: tuple[str, ...] = ()


class Implication(Contract):
    id: str = ""
    statement: str = ""
    finding_ids: tuple[str, ...] = ()
    unresolved_question: str = ""
    suggested_method: str = ""
    discriminating_results: str = ""
    conditions: tuple[str, ...] = ()


from .paper_analysis import PaperAnalysisDraft, PaperAnalysis
from .experiment_analysis import ExperimentAnalysisDraft, ExperimentAnalysis


class ReportDraft(Contract):
    """Composer owns interpretation only; execution metadata is server-derived."""
    overview: Overview
    positive_references: tuple[PositiveReference, ...] = Field(default=())
    findings: tuple[Finding, ...] = Field(default=())
    implications: tuple[Implication, ...] = Field(default=())
    limitations: tuple[str, ...] = ()
    paper_analysis: PaperAnalysisDraft | None = Field(default=None, exclude_if=lambda value: value is None)
    experiment_analysis: ExperimentAnalysisDraft | None = Field(default=None, exclude_if=lambda value: value is None)


class EvidenceIndexEntry(Contract):
    evidence_unit_id: str
    evidence_id: str
    evidence_ids: tuple[str, ...]
    fact_atom_ids: tuple[str, ...]
    task_id: str
    source_kind: SourceKind
    tool: str
    material_ids: tuple[str, ...] = ()
    material_hashes: dict[str, str] = Field(default_factory=dict)
    material_version: str = ""
    source_locators: tuple[JsonValue, ...] = ()
    source_details: tuple[dict[str, JsonValue], ...] = ()
    conditions: tuple[JsonValue, ...] = ()
    limitations: tuple[str, ...] = ()
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    executions: tuple[dict[str, JsonValue], ...] = ()
    content: JsonValue
    subject_ref: ObjectRef | None = None
    relations: tuple[EvidenceRelation, ...] = ()
    positive_basis: PositiveBasis | None = None
    validation_status: str = "unverified"
    retrieved_at: str = ""


class NetworkNode(Contract):
    id: str
    kind: Literal["input", "positive_case", "object"]
    label: str
    is_anchor: bool = False
    object_ref: ObjectRef
    evidence_unit_ids: tuple[str, ...] = ()


class NetworkEdge(Contract):
    id: str
    source: str
    target: str
    relation: str
    claim_type: ClaimType
    evidence_unit_ids: tuple[str, ...] = Field(min_length=1)
    source_kind: SourceKind
    # Every provenance kind that asserts this relation. ``source_kind`` is the
    # primary one for display; the relation itself is identified without it.
    source_kinds: tuple[SourceKind, ...] = ()
    parameters: dict[str, JsonValue] = Field(default_factory=dict)


class ReportNetwork(Contract):
    nodes: tuple[NetworkNode, ...] = ()
    edges: tuple[NetworkEdge, ...] = ()
    total_nodes: int = 0
    total_edges: int = 0
    truncated: bool = False
    layout_semantics: Literal["display_only"] = "display_only"

    @model_validator(mode="after")
    def valid_endpoints(self):
        nodes, edges = [n.id for n in self.nodes], [e.id for e in self.edges]
        if len(nodes) != len(set(nodes)) or len(edges) != len(set(edges)):
            raise ValueError("duplicate graph IDs")
        if any(e.source not in nodes or e.target not in nodes for e in self.edges):
            raise ValueError("dangling network edge")
        return self


class MethodsAndLimits(Contract):
    executed_methods: tuple[dict[str, JsonValue], ...] = ()
    search_results: tuple[dict[str, JsonValue], ...] = ()
    suggested_methods: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()


class AnalysisReport(Contract):
    schema_version: Literal["rna-analysis-report/1"] = "rna-analysis-report/1"
    report_id: str
    workspace_id: str
    status: Literal["supported", "partial", "insufficient_evidence"]
    input_scope: dict[str, JsonValue]
    overview: Overview
    positive_references: tuple[PositiveReference, ...]
    findings: tuple[Finding, ...]
    implications: tuple[Implication, ...]
    methods_and_limits: MethodsAndLimits
    evidence_index: dict[str, EvidenceIndexEntry]
    network: ReportNetwork
    paper_analysis: PaperAnalysis | None = Field(default=None, exclude_if=lambda value: value is None)
    experiment_analysis: ExperimentAnalysis | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def valid_references(self):
        ids = set(self.evidence_index)
        if any(key != entry.evidence_unit_id for key, entry in self.evidence_index.items()):
            raise ValueError("evidence index key mismatch")
        for item in (*self.overview.conclusions, *self.findings, *self.positive_references,
                     *self.network.nodes, *self.network.edges):
            if not set(item.evidence_unit_ids).issubset(ids):
                raise ValueError("report references missing evidence unit")
        if self.status == "insufficient_evidence" and (
            self.overview.conclusions or self.findings or self.positive_references or self.implications
        ):
            raise ValueError("insufficient report must not manufacture conclusions")
        return self
