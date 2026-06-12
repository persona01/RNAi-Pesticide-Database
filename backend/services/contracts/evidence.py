from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .common import ContractModel


class EvidenceCandidate(ContractModel):
    candidate_id: str
    source: Literal["schema_index", "entity_index", "gene_index", "value_index"]
    score: float = Field(ge=0.0, le=1.0)
    matched_text: str
    canonical_value: str | None = None
    matched_field: str | None = None
    table_scope: tuple[str, ...] = ()
    index_version: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class RetrievalEvidence(ContractModel):
    query_surface: dict[str, Any]
    table_hints: tuple[str, ...] = ()
    candidates: tuple[EvidenceCandidate, ...] = ()
    required_constraints: tuple[TrustedFilter, ...] = ()
    scope_hints: tuple[dict[str, Any], ...] = ()


class TrustedFilter(ContractModel):
    column: str
    operator: str
    value: Any
    source_candidate_id: str


class TrustedEntity(ContractModel):
    entity_type: str
    canonical_name: str
    source_candidate_id: str
    required_filter: TrustedFilter | None = None
    scope_hint: dict[str, Any] = Field(default_factory=dict)


class SlotConflict(ContractModel):
    field: str
    reason: str
    candidate_ids: tuple[str, ...]


class TrustedSlots(ContractModel):
    tables: tuple[str, ...]
    filters: tuple[TrustedFilter, ...] = ()
    entities: tuple[TrustedEntity, ...] = ()
    conflicts: tuple[SlotConflict, ...] = ()
