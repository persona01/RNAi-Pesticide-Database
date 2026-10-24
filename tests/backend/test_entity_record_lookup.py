"""The entity lookup joins exact aliases to database rows without guessing."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from services.ai_indexes.entity_record_lookup import EntityRecordLookup, build_entity_record_lookup
from services.ai_indexes import entity_index


def test_entity_lookup_resolves_alias_and_keeps_record_references():
    index = {"built_at": "index-v1", "records": [
        {"entity_type": "species", "canonical_name": "Tuta absoluta", "aliases": ["番茄潜叶蛾"]},
        {"entity_type": "pest_order", "canonical_name": "Lepidoptera", "aliases": ["鳞翅目"]},
    ]}
    rows = [
        {"entity_type": "species", "table": "sigs", "row_id": 7, "raw_value": "Tuta absoluta"},
        {"entity_type": "species", "table": "higs", "row_id": 9, "raw_value": "番茄潜叶蛾"},
        {"entity_type": "pest_order", "table": "sigs", "row_id": 7, "raw_value": "Lepidoptera"},
    ]
    payload = build_entity_record_lookup(index, rows)
    lookup = EntityRecordLookup(payload, index["records"])

    assert payload["raw_to_canonical"]["species"]["番茄潜叶蛾"] == "Tuta absoluta"
    assert [(row["table"], row["row_id"]) for row in lookup.records_for("番茄潜叶蛾")] == [
        ("higs", "9"), ("sigs", "7")]
    assert lookup.records_for("鳞翅目", entity_type="pest_order")[0]["row_id"] == "7"
    assert lookup.records_for("鳞翅目", entity_type="species") == []


def test_ambiguous_or_missing_alias_uses_only_identical_raw_value():
    index = {"built_at": "index-v1", "records": [
        {"entity_type": "species", "canonical_name": "Species A", "aliases": ["shared"]},
        {"entity_type": "species", "canonical_name": "Species B", "aliases": ["shared"]},
    ]}
    rows = [
        {"entity_type": "species", "table": "sigs", "row_id": 1, "raw_value": "shared"},
        {"entity_type": "species", "table": "sigs", "row_id": 2, "raw_value": "unindexed"},
    ]
    payload = build_entity_record_lookup(index, rows)
    lookup = EntityRecordLookup(payload, index["records"])

    assert "shared" not in payload["raw_to_canonical"]["species"]
    assert lookup.canonical_name("shared") is None
    assert lookup.records_for("shared")[0]["row_id"] == "1"
    assert lookup.records_for("unindexed")[0]["row_id"] == "2"
    assert lookup.records_for("Species A") == []


def test_entity_index_rejects_lookup_built_from_another_index(tmp_path, monkeypatch):
    index = {"built_at": "new-index", "records": [
        {"entity_type": "species", "canonical_name": "Tuta absoluta", "aliases": ["Tuta absoluta"]}
    ]}
    lookup = build_entity_record_lookup({**index, "built_at": "old-index"}, [
        {"entity_type": "species", "table": "sigs", "row_id": 1, "raw_value": "Tuta absoluta"}
    ])
    index_path = tmp_path / "entity_index_cache.json"
    lookup_path = tmp_path / "entity_record_lookup_cache.json"
    index_path.write_text(json.dumps(index), encoding="utf-8")
    lookup_path.write_text(json.dumps(lookup), encoding="utf-8")
    monkeypatch.setattr(entity_index, "_CACHE_PATH", index_path)
    monkeypatch.setattr(entity_index, "_RECORD_LOOKUP_PATH", lookup_path)

    loaded = entity_index.EntityIndex()
    assert loaded.lookup_database_records("Tuta absoluta") == []

    lookup["entity_index_built_at"] = "new-index"
    lookup_path.write_text(json.dumps(lookup), encoding="utf-8")
    assert entity_index.EntityIndex().lookup_database_records("Tuta absoluta") == []

    lookup = build_entity_record_lookup(index, [
        {"entity_type": "species", "table": "sigs", "row_id": 1, "raw_value": "Tuta absoluta"}
    ])
    lookup_path.write_text(json.dumps(lookup), encoding="utf-8")
    loaded = entity_index.EntityIndex()
    assert loaded.lookup_database_records("Tuta absoluta")[0]["row_id"] == "1"
