"""B-owned parameters and access checks; C owns facts and immutable evidence."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .contracts import (
    EvidenceItem, TOOL_PARAM_MODELS, AssistantModel,
)


Identifier = Annotated[str, Field(min_length=1, max_length=512, strict=True)]
WORKBENCH_TOOLS = frozenset({
    "material_evidence_query", "sequence_similarity_search", "table_summary",
})


class MaterialEvidenceParams(AssistantModel):
    material_ids: tuple[Identifier, ...] = Field(min_length=1)
    field_concepts: tuple[Identifier, ...] = ()
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1)


class CandidateEvidenceRef(AssistantModel):
    evidence_id: Identifier
    evidence_unit_id: Identifier


class SequenceSimilarityParams(AssistantModel):
    query_evidence_id: Identifier
    query_unit_id: Identifier
    candidate_refs: tuple[CandidateEvidenceRef, ...] = ()
    table_group: str | None = None
    sequence_target: Literal["rna_pesticide", "target_mrna", "both"] = "rna_pesticide"
    match_score: float = Field(default=2, gt=0, le=20, allow_inf_nan=False, strict=True)
    mismatch_penalty: float = Field(default=-0.5, ge=-20, le=0, allow_inf_nan=False, strict=True)
    gap_open: float = Field(default=-2, ge=-50, lt=0, allow_inf_nan=False, strict=True)
    gap_extend: float = Field(default=-1, ge=-20, lt=0, allow_inf_nan=False, strict=True)
    limit: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def one_candidate_scope(self):
        if bool(self.candidate_refs) == bool(self.table_group):
            raise ValueError("choose candidate_refs or table_group")
        return self


class TableSummaryParams(AssistantModel):
    material_id: Identifier
    operation: Literal["count", "range", "group_count"]
    field: Identifier | None = None
    group_by: Identifier | None = None
    limit: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def operation_fields(self):
        if self.operation == "count" and (self.field or self.group_by):
            raise ValueError("count does not take field or group_by")
        if self.operation == "range" and (not self.field or self.group_by):
            raise ValueError("range requires field only")
        if self.operation == "group_count" and (not self.group_by or self.field):
            raise ValueError("group_count requires group_by only")
        return self


WORKBENCH_PARAM_MODELS = {
    "material_evidence_query": MaterialEvidenceParams,
    "sequence_similarity_search": SequenceSimilarityParams,
    "table_summary": TableSummaryParams,
}
def register_workbench_tool_contracts():
    """Explicit parameter registration; C owns all facts models."""
    TOOL_PARAM_MODELS.update(WORKBENCH_PARAM_MODELS)


def context_value(context, name, default=None):
    return context.get(name, default) if isinstance(context, Mapping) else getattr(context, name, default)


def context_materials(context) -> dict[str, Any]:
    if context is None or not context_value(context, "report_id"):
        raise ValueError("workbench_context_required")
    selected = context_value(context, "selected_material_ids", ())
    if not isinstance(selected, (tuple, list, set, frozenset)):
        raise ValueError("workbench_invalid_context")
    if len(selected) != len(set(selected)):
        raise ValueError("workbench_invalid_context")
    materials = context_value(context, "materials", {})
    if not isinstance(materials, Mapping):
        materials = {context_value(item, "id"): item for item in materials}
    if any(mid not in materials for mid in selected):
        raise ValueError("workbench_invalid_context")
    snapshot = context_value(context, "snapshot")
    if snapshot is not None:
        if context_value(snapshot, "report_id") != context_value(context, "report_id"):
            raise ValueError("workbench_report_scope_mismatch")
        versions = {context_value(m, "id"): context_value(m, "content_hash")
                    for m in context_value(snapshot, "materials", ())}
        if any(mid not in versions or versions[mid] != context_value(materials[mid], "content_hash")
               for mid in selected):
            raise ValueError("workbench_material_version_mismatch")
    return {mid: materials[mid] for mid in selected}


def referenced_evidence_ids(params) -> tuple[str, ...]:
    if not isinstance(params, SequenceSimilarityParams):
        return ()
    return tuple(dict.fromkeys((params.query_evidence_id, *(ref.evidence_id for ref in params.candidate_refs))))


def workbench_source_sets(params, evidence_by_id=None):
    if not isinstance(params, SequenceSimilarityParams):
        return {"selected_materials"}
    if params.table_group:
        return {"database_public"}
    sources = set()
    for ref in params.candidate_refs:
        item = (evidence_by_id or {}).get(ref.evidence_id)
        for row in item.facts.get("rows", ()) if item else ():
            if row.get("evidence_unit_id") == ref.evidence_unit_id:
                sources.add("selected_materials" if row.get("material_ids") else "database_public")
    return sources


def validate_workbench_access(params, analysis_context, evidence_by_id=None):
    """Validate server scope in compiler and recheck it immediately at execution."""
    selected = context_materials(analysis_context)
    if isinstance(params, MaterialEvidenceParams):
        requested = params.material_ids
    elif isinstance(params, TableSummaryParams):
        requested = (params.material_id,)
    else:
        requested = ()
    if any(mid not in selected for mid in requested):
        raise ValueError("workbench_material_not_selected")
    if isinstance(params, TableSummaryParams):
        if context_value(selected[params.material_id], "kind") != "table":
            raise ValueError("workbench_material_kind_mismatch")
        mappings = context_value(analysis_context, "confirmed_column_mappings", {})
        mapping = mappings.get(params.material_id, {})
        if any(name not in mapping for name in (params.field, params.group_by) if name):
            raise ValueError("workbench_unconfirmed_column_mapping")
    if not isinstance(params, SequenceSimilarityParams):
        return {}
    known = evidence_by_id if evidence_by_id is not None else context_value(analysis_context, "evidence_by_id", {})
    report_id = str(context_value(analysis_context, "report_id"))
    resolved = {}
    refs = (CandidateEvidenceRef(evidence_id=params.query_evidence_id, evidence_unit_id=params.query_unit_id),
            *params.candidate_refs)
    for index, ref in enumerate(refs):
        item = known.get(ref.evidence_id)
        if (not isinstance(item, EvidenceItem) or not item.is_valid or item.status != "ok"
                or item.origin != "executed" or not item.id.startswith(f"{report_id}:")
                or item.facts.get("report_id", report_id) != report_id):
            raise ValueError("workbench_invalid_evidence_reference")
        rows = item.facts.get("rows") or ()
        matches = [row for row in rows if row.get("evidence_unit_id") == ref.evidence_unit_id]
        if len(matches) != 1:
            raise ValueError("workbench_invalid_unit_reference")
        row = matches[0]
        material_ids = set(row.get("material_ids") or ())
        if not material_ids.issubset(selected):
            raise ValueError("workbench_material_not_selected")
        if index == 0 and (not material_ids or not (
                row.get("source_kind") == "reader" or
                all(context_value(selected[mid], "kind") == "sequence" for mid in material_ids))):
            raise ValueError("workbench_query_requires_selected_sequence")
        if not material_ids and row.get("source_kind") != "database":
            raise ValueError("workbench_unscoped_evidence_reference")
        version = row.get("material_version")
        if version and len(material_ids) == 1 and version != context_value(selected[next(iter(material_ids))], "content_hash"):
            raise ValueError("workbench_material_version_mismatch")
        sequence = row.get("data", {}).get("sequence")
        if not isinstance(sequence, str) or not sequence.strip():
            raise ValueError("workbench_sequence_missing")
        resolved[item.id] = item
    return resolved


def validate_workbench_result(tool, params, facts, analysis_context):
    selected = context_materials(analysis_context)
    expected = (set(params.material_ids) if isinstance(params, MaterialEvidenceParams)
                else {params.material_id} if isinstance(params, TableSummaryParams) else set(selected))
    for row in facts["rows"]:
        ids = set(row["material_ids"])
        if not ids.issubset(expected):
            raise ValueError("workbench_result_scope_mismatch")
        if not row["evidence_unit_id"]:
            raise ValueError("workbench_result_unit_id_missing")
        if isinstance(params, (MaterialEvidenceParams, TableSummaryParams)) and not ids:
            raise ValueError("workbench_result_scope_mismatch")
        if isinstance(params, (SequenceSimilarityParams, TableSummaryParams)) and row["source_kind"] != "computation":
            row["source_kind"] = "computation"
        version = row.get("material_version")
        if version and len(ids) == 1:
            material = selected[next(iter(ids))]
            normalized = context_value(material, "normalized", {})
            expected_version = (normalized.get("result_version")
                                if context_value(material, "kind") == "paper" else None)
            if version != (expected_version or context_value(material, "content_hash")):
                raise ValueError("workbench_material_version_mismatch")
