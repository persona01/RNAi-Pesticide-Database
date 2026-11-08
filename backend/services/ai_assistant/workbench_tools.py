"""Bounded adapters over frozen, selected inputs; every row has a source."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json

from services.fact_graph.schema import variant_node_id
from services.workbench.contracts import WorkbenchEvidenceRow, WorkbenchToolFacts
from services.workbench.materials import content_hash
from .graph_tools import node_label
from .workbench_tool_contracts import (
    MaterialEvidenceParams, TableSummaryParams, validate_workbench_access,
)

# Relations a Reader variant already carries in its published graph. Source
# locators stay in ``source_locators`` and are never drawn as objects.
_RECORD_PREDICATES = frozenset({
    "VARIANT_TARGETS_GENE", "VARIANT_TARGETS_PEST", "VARIANT_USES_SEQUENCE",
    "VARIANT_HAS_CONDITION", "VARIANT_REPORTS_OUTCOME",
})


def record_relations(graph, variant_id):
    """The relations published for one Reader record, never inferred from its fields."""
    if graph is None:
        return []
    source = graph.nodes.get(variant_id)
    relations = []
    for edge in sorted(
        (edge for edge in graph.edges
         if edge.get("subject_id") == variant_id and edge.get("predicate") in _RECORD_PREDICATES),
        key=lambda edge: (str(edge.get("predicate")), str(edge.get("object_id"))),
    ):
        target = graph.nodes.get(edge.get("object_id"))
        if target is None:
            continue
        relations.append({
            "source": {"object_type": "evidence_variant", "object_id": variant_id},
            "target": {"object_type": target["node_type"], "object_id": target["node_id"]},
            "relation": str(edge["predicate"]),
            "claim_type": "reported_result",
            "source_label": node_label(source) if source else variant_id,
            "target_label": node_label(target),
        })
    return relations


def _row(context, material, key, data, *, source_kind="user_material", locators=(),
         conditions=(), limitations=(), parameters=None, subject=None, relations=()):
    return WorkbenchEvidenceRow(
        evidence_unit_id="wu:" + content_hash([context.report_id, material.id, material.content_hash, key])[:32],
        source_kind=source_kind, material_ids=(material.id,),
        material_hashes={material.id: material.content_hash},
        material_version=material.normalized.get("result_version", material.content_hash),
        data=data, source_locators=locators, conditions=conditions, limitations=limitations,
        parameters=parameters or {}, subject_ref=subject or {"object_type": "material", "object_id": material.id},
        relations=relations, retrieved_at=context.snapshot.created_at,
        validation_status="user_provided" if source_kind == "user_material" else "source_reported_unconfirmed",
    )


def _material_rows(context, material, graph_snapshot=None):
    normalized = material.normalized
    base = {"material_id": normalized.get("origin_material_id", material.id)}
    if material.kind == "text":
        text = normalized["raw_text"]
        return [_row(context, material, ["text", start], {"text": text[start:start + 4000]},
                     locators=({**base, "char_start": start, "char_end": min(start + 4000, len(text))},))
                for start in range(0, len(text), 4000)]
    if material.kind == "table":
        return [_row(context, material, ["row", number],
                     {"cells": values, "columns": normalized["columns"], "column_mapping": normalized["column_mapping"]},
                     locators=({**base, "sheet": normalized["sheet"], "row": number,
                                "column_start": 1, "column_end": len(values)},))
                for number, values in zip(normalized["row_numbers"], normalized["rows"])]
    if material.kind == "experiment":
        record = dict(normalized["record"])
        return [_row(context, material, ["experiment"], record,
                     locators=tuple({"material_id": material.id, "field": key}
                                    for key in normalized.get("provided_fields") or ()),
                     limitations=("Recorded by the user; no database or model check establishes the reported effect.",))]
    if material.kind == "database_case":
        locator = {"table_name": normalized["table"], "row_id": normalized["row_id"]}
        return [_row(context, material, locator, normalized["record"], source_kind="database",
                     locators=(locator,), subject={"object_type": "database_record",
                         "object_id": f"{normalized['table']}:{normalized['row_id']}"},
                     limitations=("A saved database reference does not itself establish a confirmed positive result.",))]
    entities = normalized["reader_entities"]
    rows = []
    for record in entities["rows"]:
        data = dict(record.get("record") or {})
        data.update({"sequence": record.get("rna_sequence", ""), "entry_id": record["entry_id"],
                     "display_label": record.get("display_label", ""),
                     "record_number": record.get("record_number"),
                     "evidence_variant_id": record["evidence_variant_id"],
                     "validation_status": record.get("validation_status", "needs_review"),
                     "review_flags": record.get("review_flags", [])})
        locators = tuple({"submission_id": entities["submission_id"], "entry_id": record["entry_id"],
                          "evidence_variant_id": record["evidence_variant_id"], "page": page}
                         for page in record.get("source_pages", ())) or (
                          {"submission_id": entities["submission_id"], "entry_id": record["entry_id"],
                           "evidence_variant_id": record["evidence_variant_id"], "locator_status": "page_missing"},)
        variant_id = variant_node_id(entities["submission_id"], record["evidence_variant_id"])
        relations = record_relations(graph_snapshot, variant_id)
        limitations = ["Reader validation status is not a confirmed positive-effect label."]
        if graph_snapshot is None:
            limitations.append("The published fact graph for this submission was unavailable; the record carries no graph relations.")
        elif not relations:
            limitations.append("The published fact graph has no relations for this record.")
        rows.append(_row(context, material, record["evidence_variant_id"], data, source_kind="reader",
                         locators=locators, conditions=(record.get("record") or {},),
                         subject={"object_type": "evidence_variant", "object_id": variant_id},
                         relations=relations, limitations=tuple(limitations)))
    return rows


def _page(rows, params, *, warnings=(), parameters=None):
    offset, limit = getattr(params, "offset", 0), params.limit
    page = rows[offset:offset + limit]
    return WorkbenchToolFacts(rows=page, total_count=len(rows), returned_count=len(page), offset=offset,
                              has_more=offset + len(page) < len(rows), warnings=warnings,
                              parameters=parameters or {}).model_dump(mode="json")


def _read(context, material_id):
    if context.material_reader is None:
        raise ValueError("workbench_material_reader_required")
    return context.material_reader(context, material_id)


@lru_cache(maxsize=1)
def _field_columns():
    """Use the existing catalog's field names at the persisted Reader boundary."""
    from .catalog import REGISTRY_PATH, EXTRA_COLUMNS
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    fields = dict(registry.get("base_fields", {}))
    for specific in registry.get("specific_fields", {}).values():
        fields.update(specific)
    columns = {key: (meta.get("db_column", key),) for key, meta in fields.items()}
    columns.update(EXTRA_COLUMNS)
    return columns


def _materials(params, context, graph_snapshot=None):
    rows, warnings = [], []
    for material_id in params.material_ids:
        material = _read(context, material_id)
        generated = _material_rows(context, material, graph_snapshot)
        if material.kind == "paper" and material.normalized["reader_entities"].get("has_more"):
            warnings.append(f"{material_id}: Reader snapshot is limited to the first 200 persisted variants.")
        if params.field_concepts:
            projected = []
            for row in generated:
                data = {}
                for key in params.field_concepts:
                    candidates = (key, *_field_columns().get(key, ())) if material.kind in {"paper", "database_case"} else (key,)
                    for candidate in candidates:
                        if candidate in row.data:
                            data[key] = row.data[candidate]
                            break
                missing = tuple(f"Requested field not present: {key}" for key in params.field_concepts if key not in data)
                projected.append(row.model_copy(update={"data": data, "limitations": (*row.limitations, *missing)}))
            generated = projected
        rows.extend(generated)
    return _page(rows, params, warnings=tuple(warnings), parameters={
        "report_id": context.report_id, "source_domain": "selected_materials",
        "field_concepts": list(params.field_concepts), "execution_complete": not warnings})


def _table(params, context):
    material = _read(context, params.material_id)
    table = material.normalized
    mapping, values, numbers = table["column_mapping"], table["rows"], table["row_numbers"]
    def locator(number, column=None):
        result = {"material_id": material.id, "sheet": table["sheet"], "row": number}
        if column is not None:
            result["column"] = column + 1
        return result
    metadata = {"operation": params.operation, "input_row_count": len(values), "report_id": context.report_id,
                "source_domain": "selected_materials", "field": params.field, "group_by": params.group_by,
                "execution_complete": True}
    rows, excluded = [], []
    if params.operation == "count":
        locators = [locator(n) for n in numbers]
        rows = [_row(context, material, ["count"], {"count": len(values), "input_row_locators": locators},
                     source_kind="computation", locators=tuple(locators), parameters=metadata)]
    else:
        field = params.field or params.group_by
        column = mapping[field]["column_index"]
        unit = mapping[field].get("unit")
        metadata.update({"column": column + 1, "unit": unit})
        if params.operation == "group_count":
            groups = defaultdict(list)
            for number, row in zip(numbers, values):
                # Preserve types and missingness; no numeric conversion for grouping.
                groups[(type(row[column]).__name__, str(row[column]))].append((number, row[column]))
            for key, group in groups.items():
                locators = [locator(n, column) for n, _ in group]
                rows.append(_row(context, material, ["group_count", field, key],
                                 {"group": group[0][1], "count": len(group), "input_row_locators": locators},
                                 source_kind="computation", locators=tuple(locators), parameters=metadata))
        else:
            # Automatically partition by explicitly mapped experimental conditions.
            condition_fields = [f for f in ("dose", "time", "timepoint", "endpoint", "unit", "species", "treatment")
                                if f in mapping and f != field]
            groups = defaultdict(list)
            for number, row in zip(numbers, values):
                raw = row[column]
                try:
                    if raw is None or isinstance(raw, bool) or (isinstance(raw, str) and not raw.strip()):
                        raise InvalidOperation
                    number_value = Decimal(str(raw))
                    if not number_value.is_finite() or not abs(number_value) < Decimal("1e300"):
                        raise InvalidOperation
                except (InvalidOperation, ValueError):
                    excluded.append({"locator": locator(number, column), "raw_value": raw, "reason": "not_finite_numeric"})
                    continue
                condition = tuple(str(row[mapping[f]["column_index"]]) for f in condition_fields)
                groups[condition].append((number, number_value))
            for condition, group in groups.items():
                locators = [locator(n, column) for n, _ in group]
                bounds = {"min": float(min(v for _, v in group)), "max": float(max(v for _, v in group)),
                          "unit": unit, "input_row_locators": locators}
                rows.append(_row(context, material, ["range", field, condition], bounds,
                    source_kind="computation", locators=tuple(locators), parameters=metadata,
                    conditions=({f: v for f, v in zip(condition_fields, condition)},),
                    limitations=("Descriptive values only; unmapped conditions cannot be controlled and no efficacy ranking is supported.",)))
    metadata["excluded_rows"] = excluded
    return _page(rows, params, parameters=metadata,
                 warnings=("Non-numeric or missing values were excluded; never substituted with zero.",) if excluded else ())


def execute_workbench_tool(call, params, analysis_context, evidence_by_id, graph_snapshot=None):
    validate_workbench_access(params, analysis_context, evidence_by_id)
    if isinstance(params, MaterialEvidenceParams):
        return _materials(params, analysis_context, graph_snapshot)
    if isinstance(params, TableSummaryParams):
        return _table(params, analysis_context)
    raise ValueError("unsupported_workbench_tool")
