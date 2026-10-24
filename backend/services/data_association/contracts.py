"""Storage-independent contracts for bounded data-association queries."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.ai_assistant.contracts import ScopeFilter


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ResearchModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class ObjectRef(ResearchModel):
    object_type: str = Field(min_length=1)
    object_id: str = Field(min_length=1)


class EvidenceQueryIntent(ResearchModel):
    intent_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    goal: str = ""
    anchor_refs: tuple[ObjectRef, ...] = Field(min_length=1)
    anchor_operator: Literal["all", "any"] = "all"
    strategy: Literal["reseed", "step"] = "reseed"
    target_type: str
    path_template_id: str
    scope: tuple[ScopeFilter, ...] = ()
    limit: int = Field(default=20, ge=1)
    offset: int = Field(default=0, ge=0)
    requested_by: str = ""
    caused_by_ref: str | None = None
    issue_id: str | None = Field(default=None, min_length=1)
    resolution_agent: Literal["agent_1", "agent_2", "agent_3"] | None = None


class Subgraph(ResearchModel):
    node_ids: tuple[str, ...] = ()
    edge_ids: tuple[str, ...] = ()
    nodes: tuple[dict[str, Any], ...] = ()
    edges: tuple[dict[str, Any], ...] = ()

    @model_validator(mode="after")
    def derive_ids(self):
        # ID-only historical workspaces remain readable. New snapshots have one
        # authority: the captured objects, never a separately maintained ID list.
        if self.nodes:
            object.__setattr__(self, "node_ids", tuple(sorted({node["node_id"] for node in self.nodes})))
        if self.edges:
            object.__setattr__(self, "edge_ids", tuple(sorted({edge["edge_id"] for edge in self.edges})))
        return self

    def merge(self, other: "Subgraph") -> "Subgraph":
        def merge_items(left, right, key):
            from copy import deepcopy
            items = {}
            for item in (*left, *right):
                identity = (item.get("build_id", ""), item[key])
                if identity in items and items[identity] != item:
                    raise ValueError("Published graph snapshot changed within one build")
                items[identity] = deepcopy(item)
            return tuple(items[key] for key in sorted(items))
        return Subgraph(nodes=merge_items(self.nodes, other.nodes, "node_id"),
                        edges=merge_items(self.edges, other.edges, "edge_id"),
                        node_ids=tuple(sorted(set(self.node_ids) | set(other.node_ids))),
                        edge_ids=tuple(sorted(set(self.edge_ids) | set(other.edge_ids))))


class OutcomeAtom(ResearchModel):
    field: str
    raw_value: Any
    unit: str | None = None
    timepoint: str | int | float | None = None
    outcome_ref: str | None = None
    measurement_id: str | None = None
    arm_id: str | None = None
    experiment_id: str | None = None
    source_locators: tuple[str, ...] = ()


class EvidenceUnit(ResearchModel):
    evidence_unit_id: str
    query_id: str
    anchor_refs: tuple[ObjectRef, ...] = ()
    subject_ref: ObjectRef
    variant_ref: str | None = None
    condition_refs: tuple[str, ...] = ()
    condition_contexts: tuple[dict[str, Any], ...] = ()
    outcome_atoms: tuple[OutcomeAtom, ...] = ()
    source_locators: tuple[str, ...] = ()
    source_details: tuple[dict[str, Any], ...] = ()
    logical_record: dict[str, Any] = Field(default_factory=dict)
    matched_path_template: str
    why_matched: str
    graph_node_ids: tuple[str, ...] = ()
    graph_edge_ids: tuple[str, ...] = ()
    validation_status: Literal["validated", "needs_review", "unresolved"] = "needs_review"
    review_flags: tuple[str, ...] = ()


class EvidenceExpansionResult(ResearchModel):
    query_id: str
    intent_id: str
    status: Literal["ok", "empty", "unsupported_query", "failed"]
    returned_count: int = Field(default=0, ge=0)
    total_count: int = Field(default=0, ge=0)
    truncated: bool = False
    offset: int = 0
    limit: int = 20
    has_more: bool = False
    page_status: Literal["ok", "empty", "page_out_of_range"] = "empty"
    evidence_units: tuple[EvidenceUnit, ...] = ()
    subgraph: Subgraph = Field(default_factory=Subgraph)
    warnings: tuple[str, ...] = ()
    error: dict[str, str] | None = None
    executed_at: str = Field(default_factory=utc_now)


class EvidenceCoverage(ResearchModel):
    covered_parts: tuple[str, ...] = ()
    missing_parts: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()


class EvidenceWorkspace(ResearchModel):
    workspace_id: str
    run_id: str
    root_document_id: str = ""
    revision: int = Field(default=0, ge=0)
    current_anchor_refs: tuple[ObjectRef, ...] = ()
    evidence_unit_ids: tuple[str, ...] = ()
    subgraph: Subgraph = Field(default_factory=Subgraph)
    query_records: tuple[dict[str, Any], ...] = ()
    coverage: EvidenceCoverage = Field(default_factory=EvidenceCoverage)

    def append(self, result: EvidenceExpansionResult, intent: EvidenceQueryIntent) -> "EvidenceWorkspace":
        """Return a new revision; previously returned workspace/unit objects survive."""
        if intent.run_id != self.run_id or result.intent_id != intent.intent_id:
            raise ValueError("workspace/query run mismatch")
        record = dict(query_id=result.query_id, intent_id=intent.intent_id,
                      path_template_id=intent.path_template_id, strategy=intent.strategy,
                      status=result.status, page_status=result.page_status,
                      intent=intent.model_dump(mode="json"),
                      returned_count=result.returned_count, total_count=result.total_count,
                      offset=result.offset, limit=result.limit,
                      truncated=result.truncated, has_more=result.has_more,
                      warnings=list(result.warnings), error=result.error,
                      evidence_unit_ids=[u.evidence_unit_id for u in result.evidence_units],
                      build_ids=sorted({item.get("build_id", "") for item in (*result.subgraph.nodes, *result.subgraph.edges)}),
                      executed_at=result.executed_at)
        return self.model_copy(update={
            "revision": self.revision + 1,
            "current_anchor_refs": intent.anchor_refs if result.status in {"ok", "empty"} else self.current_anchor_refs,
            "evidence_unit_ids": tuple(dict.fromkeys((*self.evidence_unit_ids, *(u.evidence_unit_id for u in result.evidence_units)))),
            "subgraph": self.subgraph.merge(result.subgraph),
            "query_records": (*self.query_records, record),
        })
