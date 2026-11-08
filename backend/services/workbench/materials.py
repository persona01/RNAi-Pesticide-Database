"""Bounded input validation and source normalization; no model-produced facts."""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

class WorkbenchError(ValueError):
    def __init__(self, message, status_code=422, code="INVALID_WORKBENCH_INPUT", **details):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.details = details


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MaterialInput(InputModel):
    id: StrictStr = Field(min_length=1)
    kind: Literal["paper", "table", "text", "database_case", "experiment"]
    title: StrictStr = Field(default="")
    source: dict[str, Any]
    # Round-tripped derived fields are discarded and recomputed by the server.
    content_hash: StrictStr | None = None
    normalized: dict[str, Any] | None = None


class LocalRequestInput(InputModel):
    id: StrictStr = Field(min_length=1)
    material_id: StrictStr = Field(min_length=1)
    text: StrictStr = Field(min_length=1)


class SelectionInput(InputModel):
    material_ids: list[StrictStr] = Field(default_factory=list)
    request_ids: list[StrictStr] = Field(default_factory=list)


class WorkspaceInput(InputModel):
    schema_version: Literal["ai-workspace/1"] = "ai-workspace/1"
    materials: list[MaterialInput] = Field(default_factory=list)
    requests: list[LocalRequestInput] = Field(default_factory=list)
    selection: SelectionInput = Field(default_factory=SelectionInput)


def content_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def check_size(value):
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise WorkbenchError("Input must contain finite JSON values") from exc


def _source_keys(source, allowed, required=()):
    if set(source) - set(allowed) or not set(required).issubset(source):
        raise WorkbenchError("Invalid material source fields")


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise WorkbenchError("Material text must be nonempty")
    return value


def normalize_table(source):
    _source_keys(source, {"format", "sheet", "sheet_name", "columns", "rows", "column_mapping", "row_numbers"},
                 {"columns", "rows"})
    columns, rows = source["columns"], source["rows"]
    if (not isinstance(columns, list) or not columns
            or any(not isinstance(c, str) for c in columns)
            or not isinstance(rows, list)):
        raise WorkbenchError("Table requires column names and rows")
    explicit_numbers = None
    if rows and isinstance(rows[0], dict):
        converted, explicit_numbers = [], []
        for row in rows:
            if not isinstance(row, dict):
                raise WorkbenchError("Mixed table row formats")
            _source_keys(row, {"row_number", "cells"}, {"row_number", "cells"})
            cells = row["cells"]
            if not isinstance(cells, list) or len(cells) != len(columns):
                raise WorkbenchError("Table cells must match column count")
            for i, cell in enumerate(cells, 1):
                if not isinstance(cell, dict):
                    raise WorkbenchError("Invalid table cell")
                _source_keys(cell, {"column_number", "value"}, {"column_number", "value"})
                if type(cell["column_number"]) is not int or cell["column_number"] != i:
                    raise WorkbenchError("Invalid original column coordinate")
            explicit_numbers.append(row["row_number"])
            converted.append([cell["value"] for cell in cells])
        rows = converted
    for row in rows:
        if not isinstance(row, list) or len(row) != len(columns):
            raise WorkbenchError("Table rows must match the column count")
        if any(value is not None and (isinstance(value, (dict, list)) or not isinstance(value, (str, int, float, bool))) for value in row):
            raise WorkbenchError("Table cells must contain scalar values")
    mapping = source.get("column_mapping", {})
    if not isinstance(mapping, dict):
        raise WorkbenchError("Column mapping must be an object")
    confirmed = {}
    for domain, entry in mapping.items():
        # A's explicit mapping action supplies one-based column coordinates.
        if type(entry) is int and 1 <= entry <= len(columns):
            confirmed[domain] = {"column_index": entry - 1, "column": columns[entry - 1], "confirmed": True}
            continue
        if not isinstance(domain, str) or not isinstance(entry, dict):
            raise WorkbenchError("Column mappings require column, unit, and explicit confirmed fields")
        _source_keys(entry, {"column", "unit", "confirmed"}, {"column", "confirmed"})
        if entry["column"] not in columns or entry["confirmed"] is not True:
            raise WorkbenchError("Column mapping must be explicitly confirmed")
        if "unit" in entry and not isinstance(entry["unit"], str):
            raise WorkbenchError("Column unit must be text")
        if columns.count(entry["column"]) != 1:
            raise WorkbenchError("Duplicate header requires a column coordinate")
        confirmed[domain] = {**entry, "column_index": columns.index(entry["column"])}
    numbers = explicit_numbers if explicit_numbers is not None else source.get("row_numbers", list(range(2, len(rows) + 2)))
    if (not isinstance(numbers, list) or len(numbers) != len(rows)
            or any(type(n) is not int or n < 1 for n in numbers) or len(set(numbers)) != len(numbers)):
        raise WorkbenchError("Invalid original table row numbers")
    sheet = source.get("sheet", source.get("sheet_name", "Sheet1"))
    if not isinstance(sheet, str):
        raise WorkbenchError("Invalid sheet name")
    return {"sheet": sheet, "columns": columns, "rows": rows,
            "row_numbers": numbers, "column_mapping": confirmed,
            "formulas_executed": False, "missing_values_are_zero": False}


_EXPERIMENT_KEYS = {"target_gene", "target_pest", "rna_type", "sequence", "delivery", "efficacy"}
_EXPERIMENT_SEQUENCE = re.compile(r"[ACGTURYSWKMBDHVN]+")
EXPERIMENT_ENDPOINTS = ("Mortality", "Survival rate", "Knockdown efficiency")
# Canonical metric spellings read by services.workbench.efficacy_analysis.metrics.
_EXPERIMENT_ENDPOINT_FIELDS = {
    "Mortality": ("Mortality", "{value:g}%"),
    "Survival rate": ("Survival rate", "{value:g}%"),
    "Knockdown efficiency": ("Knockdown Efficiency", "{value:g}%"),
}


def normalize_experiment(source):
    """Validate a self-reported record; only filled fields are stored and named canonically."""
    _source_keys(source, _EXPERIMENT_KEYS)
    record, provided = {}, []

    def text_field(key, limit):
        value = source.get(key)
        if value is None:
            return ""
        if not isinstance(value, str) or not value.strip():
            raise WorkbenchError(f"{key.replace('_', ' ')} must be nonempty text")
        if len(value.strip()) > limit:
            raise WorkbenchError(f"{key.replace('_', ' ')} is too long")
        return value.strip()

    gene = text_field("target_gene", 200)
    if gene:
        record["target_gene"] = gene
        provided.append("target_gene")
    pest = text_field("target_pest", 200)
    if pest:
        record["target_pest"] = pest
        provided.append("target_pest")
    if source.get("rna_type") is not None:
        rna_type = source["rna_type"]
        if rna_type not in {"siRNA", "dsRNA", "unclassified"}:
            raise WorkbenchError("Unsupported RNA type")
        record["rna_type"] = rna_type
        provided.append("rna_type")
    if source.get("sequence") is not None:
        sequence = source["sequence"]
        if not isinstance(sequence, str):
            raise WorkbenchError("Sequence must be text")
        letters = re.sub(r"\s+", "", sequence).upper()
        if not letters or not _EXPERIMENT_SEQUENCE.fullmatch(letters):
            raise WorkbenchError("Sequence contains unsupported nucleotide characters")
        if len(letters) > 200000:
            raise WorkbenchError("Sequence is too long")
        record["sequence"] = letters
        record["sequence_length"] = len(letters)
        provided.append("sequence")
    delivery = text_field("delivery", 300)
    if delivery:
        record["delivery_material"] = delivery
        provided.append("delivery")
    if source.get("efficacy") is not None:
        efficacy = source["efficacy"]
        if not isinstance(efficacy, dict):
            raise WorkbenchError("Invalid efficacy entry")
        _source_keys(efficacy, {"endpoint", "value", "unit"}, {"endpoint", "value"})
        endpoint = efficacy["endpoint"]
        if endpoint not in EXPERIMENT_ENDPOINTS:
            raise WorkbenchError("Unsupported efficacy endpoint")
        value = efficacy["value"]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            raise WorkbenchError("Efficacy value must be a finite non-negative number")
        unit = efficacy.get("unit", "%")
        if not isinstance(unit, str) or not unit.strip():
            raise WorkbenchError("Invalid efficacy unit")
        unit = unit.strip()
        if unit == "%" and value > 100:
            raise WorkbenchError("A percentage cannot exceed 100")
        record["efficacy_endpoint"] = endpoint
        record["efficacy_value"] = float(value)
        record["efficacy_unit"] = unit
        field, template = _EXPERIMENT_ENDPOINT_FIELDS[endpoint]
        record[field] = template.format(value=value)
        provided.append("efficacy")
    if not provided:
        raise WorkbenchError("Enter at least one experiment field")
    return {"record": record, "provided_fields": provided,
            "transformations": ["remove whitespace", "uppercase"] if "sequence" in provided else [],
            "unit_conversion": False}


def normalize_reader_status(status):
    """Adapt Reader completion at the workbench boundary without requiring stage."""
    return "completed" if status == "done" else status


def normalize_material(material, owner, reader_lookup, case_lookup):
    value = material.model_dump(exclude={"normalized", "content_hash"})
    source, kind = value["source"], value["kind"]
    if kind == "table":
        normalized = normalize_table(source)
    elif kind == "text":
        _source_keys(source, {"format", "raw_text", "labels"}, {"raw_text"})
        if source.get("format", "text") != "text":
            raise WorkbenchError("Unsupported text format")
        normalized = {"raw_text": _text(source["raw_text"]), "labels_status": "user_provided"}
    elif kind == "experiment":
        normalized = normalize_experiment(source)
    elif kind == "paper":
        _source_keys(source, {"submission_id"}, {"submission_id"})
        submission_id = source["submission_id"]
        if type(submission_id) is not int or submission_id < 1:
            raise WorkbenchError("Invalid submission ID")
        submission = reader_lookup(submission_id, owner, None)
        if submission is None:
            raise WorkbenchError("Material not found", 404, "NOT_FOUND")
        normalized = {"submission_id": submission_id, "status": normalize_reader_status(submission["status"]),
                      "source_file": submission.get("source_file"), "sha256": submission.get("sha256"),
                      "result_version": str(submission.get("finished_at") or submission.get("updated_at") or "")}
    else:
        _source_keys(source, {"table", "row_id", "record_id", "evidence_variant_id", "variant_id"}, {"table"})
        if "row_id" in source and "record_id" in source and source["row_id"] != source["record_id"]:
            raise WorkbenchError("Conflicting database case references")
        canonical = {"table": source["table"], "row_id": source.get("row_id", source.get("record_id"))}
        if source.get("evidence_variant_id") or source.get("variant_id"):
            canonical["evidence_variant_id"] = source.get("evidence_variant_id", source.get("variant_id"))
        normalized = case_lookup(canonical)
        if normalized is None:
            raise WorkbenchError("Database case not found", 404, "NOT_FOUND")
    value["normalized"] = normalized
    value["content_hash"] = content_hash({"kind": kind, "source": source})
    return value


def validate_selection(material_ids, request_ids, materials, requests):
    by_material = {m["id"]: m for m in materials}
    by_request = {r["id"]: r for r in requests}
    if not set(material_ids).issubset(by_material) or not set(request_ids).issubset(by_request):
        raise WorkbenchError("Selection references missing inputs")


def normalize_state(state, owner, reader_lookup, case_lookup):
    check_size(state)
    parsed = WorkspaceInput.model_validate(state)
    materials = [normalize_material(m, owner, reader_lookup, case_lookup) for m in parsed.materials]
    requests = [r.model_dump() for r in parsed.requests]
    material_ids, request_ids = {m["id"] for m in materials}, {r["id"] for r in requests}
    if len(material_ids) != len(materials) or len(request_ids) != len(requests):
        raise WorkbenchError("Material and request IDs must be unique")
    if any(r["material_id"] not in material_ids for r in requests):
        raise WorkbenchError("Local request references a missing material")
    selection = parsed.selection.model_dump()
    selection["material_ids"] = list(dict.fromkeys(selection["material_ids"]))
    selection["request_ids"] = list(dict.fromkeys(
        rid for rid in selection["request_ids"]
        if rid in {request["id"] for request in requests}
        and next(request["material_id"] for request in requests if request["id"] == rid)
        in selection["material_ids"]
    ))
    validate_selection(**selection, materials=materials, requests=requests)
    result = {"schema_version": "ai-workspace/1", "materials": materials, "requests": requests, "selection": selection}
    check_size(result)
    return result
