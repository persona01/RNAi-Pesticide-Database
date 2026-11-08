"""B-owned parameters and access checks; C owns facts and immutable evidence."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .contracts import TOOL_PARAM_MODELS, AssistantModel


Identifier = Annotated[str, Field(min_length=1, max_length=512, strict=True)]
WORKBENCH_TOOLS = frozenset({
    "material_evidence_query", "table_summary",
})


class MaterialEvidenceParams(AssistantModel):
    material_ids: tuple[Identifier, ...] = Field(min_length=1)
    field_concepts: tuple[Identifier, ...] = ()
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1)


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


def workbench_source_sets(params, evidence_by_id=None):
    return {"selected_materials"}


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
    return {}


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
        if isinstance(params, TableSummaryParams) and row["source_kind"] != "computation":
            row["source_kind"] = "computation"
        version = row.get("material_version")
        if version and len(ids) == 1:
            material = selected[next(iter(ids))]
            normalized = context_value(material, "normalized", {})
            expected_version = (normalized.get("result_version")
                                if context_value(material, "kind") == "paper" else None)
            if version != (expected_version or context_value(material, "content_hash")):
                raise ValueError("workbench_material_version_mismatch")
