"""Exact entity-name and database-row lookup derived from an EntityIndex cache."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
import hashlib
import json

from ._common import normalize_text


ENTITY_TYPES = ("species", "pest_order")
LOOKUP_VERSION = 1


def index_fingerprint(index_data: Mapping) -> str:
    source = json.dumps(index_data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _exact_names(index_records: Iterable[Mapping]) -> dict[str, dict[str, set[str]]]:
    names = {entity_type: defaultdict(set) for entity_type in ENTITY_TYPES}
    for record in index_records:
        entity_type = record.get("entity_type")
        canonical = str(record.get("canonical_name") or "").strip()
        if entity_type not in names or not canonical:
            continue
        for term in (canonical, *(record.get("aliases") or [])):
            key = normalize_text(term)
            if key:
                names[entity_type][key].add(canonical)
    return names


def build_entity_record_lookup(index_data: Mapping, rows: Iterable[Mapping]) -> dict:
    """Keep every raw row; map to a canonical name only when its alias is unique."""
    exact = _exact_names(index_data.get("records") or [])
    raw_to_canonical = {entity_type: {} for entity_type in ENTITY_TYPES}
    raw_to_records = {entity_type: defaultdict(list) for entity_type in ENTITY_TYPES}
    canonical_to_records = {entity_type: defaultdict(list) for entity_type in ENTITY_TYPES}
    for row in rows:
        entity_type = row.get("entity_type")
        table = str(row.get("table") or "").strip()
        row_id = row.get("row_id")
        raw_value = str(row.get("raw_value") or "").strip()
        key = normalize_text(raw_value)
        if entity_type not in raw_to_canonical or not table or row_id is None or not key:
            continue
        reference = {"table": table, "row_id": str(row_id), "raw_value": raw_value}
        raw_to_records[entity_type][key].append(reference)
        names = exact[entity_type].get(key, set())
        if len(names) != 1:
            continue
        canonical = next(iter(names))
        raw_to_canonical[entity_type][key] = canonical
        canonical_to_records[entity_type][canonical].append(reference)

    def sorted_records(mapping):
        return {key: sorted(values, key=lambda item: (item["table"], item["row_id"], item["raw_value"]))
                for key, values in sorted(mapping.items())}

    return {
        "version": LOOKUP_VERSION,
        "entity_index_built_at": index_data.get("built_at"),
        "entity_index_fingerprint": index_fingerprint(index_data),
        "raw_to_canonical": {kind: dict(sorted(values.items())) for kind, values in raw_to_canonical.items()},
        "raw_to_records": {kind: sorted_records(values) for kind, values in raw_to_records.items()},
        "canonical_to_records": {kind: sorted_records(values) for kind, values in canonical_to_records.items()},
    }


class EntityRecordLookup:
    def __init__(self, payload: Mapping, index_records: Iterable[Mapping]):
        if payload.get("version") != LOOKUP_VERSION:
            raise ValueError("Unsupported entity record lookup version")
        self.raw_to_canonical = payload["raw_to_canonical"]
        self.raw_to_records = payload["raw_to_records"]
        self.canonical_to_records = payload["canonical_to_records"]
        self._exact = _exact_names(index_records)

    def canonical_name(self, value: str, *, entity_type: str = "species") -> str | None:
        names = self._exact.get(entity_type, {}).get(normalize_text(value), set())
        return next(iter(names)) if len(names) == 1 else None

    def records_for(self, value: str, *, entity_type: str = "species") -> list[dict]:
        if entity_type not in ENTITY_TYPES:
            return []
        canonical = self.canonical_name(value, entity_type=entity_type)
        if canonical:
            records = self.canonical_to_records[entity_type].get(canonical)
            if records:
                return list(records)
        return list(self.raw_to_records[entity_type].get(normalize_text(value), []))
