"""Bounded adapters over frozen, selected inputs; every row has a source."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json

from services.workbench.contracts import WorkbenchEvidenceRow, WorkbenchToolFacts
from services.workbench.materials import content_hash
from .workbench_tool_contracts import (
    MaterialEvidenceParams, TableSummaryParams, validate_workbench_access,
)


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


def _material_rows(context, material):
    normalized = material.normalized
    base = {"material_id": normalized.get("origin_material_id", material.id)}
    if material.kind == "sequence":
        return [_row(context, material, ["record", r["record_id"]], r,
                     locators=({**base, "record_id": r["record_id"], "start": 1, "end": r["length"]},),
                     limitations=("Sequence and labels are user supplied; no experimental effect is established.",))
                for r in normalized["records"]]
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
        rows.append(_row(context, material, record["evidence_variant_id"], data, source_kind="reader",
                         locators=locators, conditions=(record.get("record") or {},),
                         subject={"object_type": "evidence_variant", "object_id": record["evidence_variant_id"]},
                         limitations=("Reader validation status is not a confirmed positive-effect label.",)))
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


def _materials(params, context):
    rows, warnings = [], []
    for material_id in params.material_ids:
        material = _read(context, material_id)
        generated = _material_rows(context, material)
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
                if getattr(context, "sequence_chat", False) and material.kind == "sequence":
                    data.update({key: row.data[key] for key in
                                 ("length", "length_class", "rna_class", "class_source") if key in row.data})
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


def _sequence(params, context, evidence):
    from services.sequence_service import sequence_similarity_search
    from .catalog import TABLE_GROUPS
    def unit(eid, uid):
        return next(r for r in evidence[eid].facts["rows"] if r["evidence_unit_id"] == uid)
    query = unit(params.query_evidence_id, params.query_unit_id)
    for mid in query["material_ids"]:
        _read(context, mid)  # Current authorization, even for already-read evidence.
    options = {key: getattr(params, key) for key in ("match_score", "mismatch_penalty", "gap_open", "gap_extend")}
    options.update(results_count=params.limit, sequence_target=params.sequence_target)
    if params.candidate_refs:
        candidates = []
        for ref in params.candidate_refs:
            row = unit(ref.evidence_id, ref.evidence_unit_id)
            for mid in row["material_ids"]:
                _read(context, mid)
            candidates.append({"sequence": row["data"]["sequence"], "evidence_unit_id": ref.evidence_unit_id,
                               "source_locators": row["source_locators"], "subject_ref": row.get("subject_ref"),
                               "material_ids": row["material_ids"]})
        result = sequence_similarity_search(query["data"]["sequence"], candidates, **options)
    else:
        from database import get_db
        from .resource_budget import RESOURCE_BUDGET
        if getattr(context, "sequence_chat", False) and context.selected_rna_class != "unclassified":
            options["rna_class"] = context.selected_rna_class
        with RESOURCE_BUDGET.acquire("db"):
            conn = get_db()
            try:
                result = sequence_similarity_search(query["data"]["sequence"], conn=conn,
                    databases=TABLE_GROUPS[params.table_group], **options)
            finally:
                conn.close()
    method = {**result["method"], "implementation_version": "workbench-sw/1", "search_scope": result["scope"],
              "report_id": context.report_id, "query_evidence_id": params.query_evidence_id,
              "query_unit_id": params.query_unit_id, "table_group": params.table_group,
              "source_domain": "database_public" if params.table_group else "selected_materials",
              "execution_complete": not result["scope"]["truncated"]}
    rows = []
    for index, alignment in enumerate(result["results"]):
        subject = alignment.get("subject_ref") or {"object_type": "database_record",
                        "object_id": f"{alignment.get('database')}:{alignment.get('row_id')}"}
        subject_locators = alignment.get("source_locators") or [{"table_name": alignment.get("database"),
                           "row_id": alignment.get("row_id"), "field": alignment.get("sequence_field")}]
        material_ids = tuple(dict.fromkeys((*query["material_ids"], *alignment.get("material_ids", ()))))
        rows.append(WorkbenchEvidenceRow(
            evidence_unit_id="wu:" + content_hash([context.report_id, params.model_dump(mode="json"), index, subject])[:32],
            source_kind="computation", material_ids=material_ids, source_locators=(*query["source_locators"], *subject_locators),
            data=alignment, parameters=method, subject_ref=query.get("subject_ref"),
            relations=({"source": query["subject_ref"], "target": subject, "relation": "该区间序列相似",
                        "claim_type": "computed_relation"},) if query.get("subject_ref") else (),
            limitations=tuple(result["scope"]["limitations"]), retrieved_at=context.snapshot.created_at))
    # Counts describe returned computed alignments, never an unsearched database.
    warnings = tuple(result["scope"]["limitations"])
    if result["scope"]["truncated"] or result["scope"]["results_truncated"]:
        warnings += ("Bounded search/result selection was truncated; counts are not database totals.",)
    return _page(rows, params, warnings=warnings, parameters=method)


def execute_workbench_tool(call, params, analysis_context, evidence_by_id):
    validate_workbench_access(params, analysis_context, evidence_by_id)
    if isinstance(params, MaterialEvidenceParams):
        return _materials(params, analysis_context)
    if isinstance(params, TableSummaryParams):
        return _table(params, analysis_context)
    return _sequence(params, analysis_context, evidence_by_id)
