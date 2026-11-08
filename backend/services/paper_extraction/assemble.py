"""Merge validated records into rows and project them onto database columns.

Two records are the same row when they agree on the identity fields below.
Doses of the same condition are collected into one cell; a second, different
value for a single-valued field is kept as a conflict instead of overwriting.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .fields import COLUMNS, allowed_for

# Fields that decide whether two records are the same row.
IDENTITY = (
    "target_pest",
    "pest_developmental_stage",
    "target_gene",
    "rna_type",
    "application_method",
    "delivery_material",
    "feeding_material",
    "rna_sequence",
    "duration",
)

MULTI_VALUE = {"dosage", "phenotype", "notes"}
GENE_SPLIT = re.compile(r"\s*(?:\+|;|,|\band\b)\s*", re.IGNORECASE)


def _plain(value: str) -> str:
    return re.sub(r"[\s\u00a0]+", " ", (value or "")).strip()


def gene_parts(value: str) -> tuple[str, ...]:
    parts = [re.sub(r"\s+", "", item).strip() for item in GENE_SPLIT.split(value or "")]
    keys = sorted({item.casefold() for item in parts if item})
    return tuple(keys)


def sequence_key(value: str) -> str:
    letters = re.sub(r"[^A-Za-z]", "", value or "").upper().replace("U", "T")
    return letters


def _identity_value(name: str, fields: dict):
    raw = fields.get(name, "")
    if name == "target_gene":
        return gene_parts(raw)
    if name == "rna_sequence":
        return sequence_key(raw)
    return _plain(raw).casefold()


def identity_of(fields: dict) -> tuple:
    return tuple(_identity_value(name, fields) for name in IDENTITY)


def compatible(left: dict, right: dict) -> tuple[bool, int]:
    """Whether two field sets can be the same row, plus how many fields agree.

    An identity field that is empty on either side does not separate the rows:
    a record that simply did not state the material still belongs to the row.
    """
    agreed = 0
    for name in IDENTITY:
        a = _identity_value(name, left)
        b = _identity_value(name, right)
        if not a or not b:
            continue
        if a != b:
            return False, 0
        agreed += 1
    return True, agreed


def _split_multi(value: str) -> list[str]:
    return [item.strip() for item in re.split(r";|,", value or "") if item.strip()]


@dataclass
class AssemblyResult:
    rows: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


def assemble(validated_records: list[dict]) -> AssemblyResult:
    """Group validated records by identity and project each group onto columns."""
    groups: list[dict] = []
    conflicts: list[dict] = []

    def best_group(fields: dict) -> dict | None:
        best, best_score = None, -1
        for group in groups:
            ok, score = compatible(group["fields"], fields)
            if ok and score > best_score:
                best, best_score = group, score
        return best

    for record in validated_records:
        fields = dict(record.get("fields") or {})
        group = best_group(fields)
        if group is None:
            group = {"fields": {}, "positions": {}, "mixed": [], "outcomes": [],
                     "issues": [], "members": 0}
            groups.append(group)
        group["members"] += 1
        group["issues"].extend(record.get("issues") or [])
        for name, position in (record.get("positions") or {}).items():
            group["positions"].setdefault(name, position)
        for outcome in record.get("outcomes") or []:
            key = (outcome.get("field"), outcome.get("label"), outcome.get("text"))
            if not any((item.get("field"), item.get("label"), item.get("text")) == key
                       for item in group["outcomes"]):
                group["outcomes"].append(dict(outcome))
        if record.get("mixed"):
            for entry in record["mixed"].split("|"):
                entry = entry.strip()
                if entry and entry not in group["mixed"]:
                    group["mixed"].append(entry)
        for name, value in fields.items():
            current = group["fields"].get(name)
            if not current:
                group["fields"][name] = value
                continue
            if name in MULTI_VALUE:
                merged = list(dict.fromkeys(_split_multi(current) + _split_multi(value)))
                group["fields"][name] = ", ".join(merged)
                continue
            if _plain(current).casefold() != _plain(value).casefold():
                conflicts.append({
                    "identity": identity_of(group["fields"]),
                    "field": name,
                    "kept": current,
                    "alternative": value,
                })

    result = AssemblyResult()
    for group in groups:
        # One cell per effect field: join the labelled outcomes of this condition.
        by_field: dict[str, list[str]] = {}
        for outcome in group["outcomes"]:
            label, text = outcome.get("label") or "", outcome.get("text") or ""
            segment = f"{label}: {text}" if label else text
            bucket = by_field.setdefault(outcome.get("field") or "phenotypic_result", [])
            if segment and segment not in bucket:
                bucket.append(segment)
        for field_name, segments in by_field.items():
            base = group["fields"].get(field_name, "")
            if base and not any(base.casefold() in segment.casefold() for segment in segments):
                segments.insert(0, base)
            group["fields"][field_name] = "; ".join(segments)

        row_category = str(group["fields"].get("category") or "").strip().casefold()
        allowed = allowed_for(row_category)
        row = {COLUMNS[name]: value for name, value in group["fields"].items()
               if name in COLUMNS and name in allowed}
        row["Mixed"] = " | ".join(group["mixed"])
        result.rows.append({
            "record": row,
            "mixed": row["Mixed"],
            "fields": group["fields"],
            "positions": group["positions"],
            "outcomes": group["outcomes"],
            "issues": group["issues"],
            "members": group["members"],
        })
    result.conflicts = conflicts
    result.stats = {
        "records_in": len(validated_records),
        "rows_out": len(result.rows),
        "conflicts": len(result.conflicts),
        "rows_with_mixed": sum(1 for row in result.rows if row["mixed"]),
        "mixed_entries": sum(len(row["mixed"].split("|")) if row["mixed"] else 0
                             for row in result.rows),
        "outcomes": sum(len(row["outcomes"]) for row in result.rows),
    }
    return result
