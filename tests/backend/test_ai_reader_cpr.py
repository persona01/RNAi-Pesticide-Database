from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_reader_pipeline.contract import build_contract
from services.ai_reader_pipeline.cpr import migrate_to_cpr_v2
from services.ai_reader_pipeline.presentation import build_public_result

REGISTRY = json.loads((BACKEND_DIR / "config" / "schema_registry.json").read_text(encoding="utf-8"))


def envelope(records=None, contexts=None):
    contract = build_contract(records or [{"category": "sigs", "target_gene": "geneA",
                                           "rna_sequence": "ATGC", "phenotypic_result": "reduced fecundity"}],
                              field_registry=REGISTRY, candidate_contexts=contexts)
    return {"schema_version": "ai-reader-entry-evidence", "document_id": "paper-sha",
            "entries": contract.entries, "evidence_variants": contract.evidence_variants,
            "db_projections": contract.projections, "diagnostics": {}}


def test_migration_is_copying_idempotent_and_publicly_compatible():
    legacy = envelope(contexts=[{"source_pages": [3]}])
    original = deepcopy(legacy)
    migrated = migrate_to_cpr_v2(legacy, submission_id=1)
    assert legacy == original
    assert migrated == migrate_to_cpr_v2(migrated, submission_id=1)
    assert migrated["contract_version"] == "2"
    assert migrated["experiments"] == migrated["arms"] == migrated["author_claims"] == []
    assert migrated["publication"] == {}
    assert migrated["db_projections"] == original["db_projections"]
    assert build_public_result(migrated, classification={}, document={}) == build_public_result(legacy, classification={}, document={})
    assert migrated["measurements"][0]["logical_field"] == "phenotypic_result"
    assert migrated["measurements"][0]["usable"] is True


def test_owner_quote_is_not_field_quote_and_duplicate_sources_survive():
    record = {"category": "sigs", "target_gene": "geneA", "rna_sequence": "ATGC",
              "phenotypic_result": "reduced fecundity",
              "owner_binding": {"target_genes": ["geneA"], "source_quote": "geneA reduced fecundity"}}
    legacy = envelope([record, record], [
        {"candidate_id": "w001-r001", "source_pages": [3], "source_window": "geneA reduced fecundity"},
        {"candidate_id": "w003-r001", "source_pages": [7], "source_window": "geneA reduced fecundity"},
    ])
    assert len(legacy["evidence_variants"]) == 1
    assert legacy["evidence_variants"][0]["source_pages"] == [3, 7]
    migrated = migrate_to_cpr_v2(legacy, submission_id=1)
    locators = migrated["source_locators"]
    field = [item for item in locators if item["logical_field"] == "phenotypic_result"]
    assert {item["page"] for item in field} == {3, 7}
    assert all(item["precision"] == "page" and item["quote"] == "" for item in field)
    assert len(migrated["measurements"][0]["source_ids"]) == 2
    quotes = [item for item in locators if item["logical_field"] == "owner_binding"]
    assert len(quotes) == 2
    assert all(item["precision"] == "quote" and item["locator_status"] == "verified" for item in quotes)
    assert all(item["source_id"].startswith("source:paper:") for item in locators)
    assert "source_window" not in json.dumps(migrated)
    public = json.dumps(build_public_result(migrated, classification={}, document={}))
    assert "source_locators" not in public and "geneA reduced fecundity" not in public


def test_missing_source_stays_unresolved_and_measurement_owner_mismatch_is_unusable():
    record = {"category": "sigs", "target_gene": "geneA", "rna_sequence": "ATGC",
              "phenotypic_result": "reduced fecundity",
              "owner_binding": {"target_genes": ["geneB"], "source_quote": "unverified"}}
    migrated = migrate_to_cpr_v2(envelope([record]))
    assert migrated["measurements"][0]["usable"] is False
    assert migrated["unresolved_items"]
    fields = [source for source in migrated["source_locators"] if source["logical_field"] != "owner_binding"]
    assert all(source["precision"] == "unresolved" and source["locator_status"] == "missing" for source in fields)


def test_grounded_mismatch_does_not_restore_rejected_outcome():
    record = {"category": "sigs", "target_gene": "geneA", "rna_sequence": "ATGC",
              "phenotypic_result": "reduced fecundity",
              "owner_binding": {"target_genes": ["geneB"], "source_quote": "geneB reduced fecundity"}}
    migrated = migrate_to_cpr_v2(envelope([record], [{"source_window": "geneB reduced fecundity"}]))
    assert migrated["measurements"] == []


def test_source_ids_ignore_candidate_ids_but_respect_submission_scope():
    first = envelope(contexts=[{"source_pages": [3], "candidate_id": "w001-r001"}])
    second = deepcopy(first)
    second["evidence_variants"][0]["candidate_id"] = "w999-r222"
    a = migrate_to_cpr_v2(first, submission_id=1)
    b = migrate_to_cpr_v2(second, submission_id=1)
    c = migrate_to_cpr_v2(a, submission_id=2)
    assert a["source_locators"] == b["source_locators"]
    assert {item["source_id"] for item in a["source_locators"]}.isdisjoint(
        item["source_id"] for item in c["source_locators"])


def test_registry_alias_preserves_higs_double_space_column():
    result = envelope([{"category": "higs", "target_gene": "geneA", "transgenic_site": "chloroplast"}])
    migrated = migrate_to_cpr_v2(result)
    assert migrated["db_projections"][0]["record"]["Transgenic  Site"] == "chloroplast"
    assert "transgenic_site" in {item["logical_field"] for item in migrated["source_locators"]}


def test_v2_rescope_preserves_richer_facts_and_remaps_all_references():
    richer = {"schema_version": "ai-reader-entry-evidence", "contract_version": "2",
              "document_id": "paper-sha", "source_locators": [
                  {"source_id": "source:paper:custom", "source_type": "paper", "document_id": "paper-sha",
                   "submission_id": None, "figure_or_table": "Figure 2B", "quote": "42% mortality",
                   "precision": "quote", "locator_status": "verified", "logical_field": "phenotypic_result"}],
              "measurements": [{"measurement_id": "custom-measurement", "experiment_id": "exp1",
                                "value": "42% mortality", "source_ids": ["source:paper:custom"]}],
              "experiments": [{"experiment_id": "exp1", "measurement_ids": ["custom-measurement"]}]}
    original = deepcopy(richer)
    migrated = migrate_to_cpr_v2(richer, submission_id=17)
    source = migrated["source_locators"][0]
    measurement = migrated["measurements"][0]
    assert richer == original
    assert source["figure_or_table"] == "Figure 2B" and source["quote"] == "42% mortality"
    assert source["submission_id"] == measurement["submission_id"] == 17
    assert measurement["source_ids"] == [source["source_id"]]
    assert measurement["experiment_id"] == "exp1" and measurement["value"] == "42% mortality"
    assert migrated["experiments"][0]["measurement_ids"] == [measurement["measurement_id"]]
    assert migrated == migrate_to_cpr_v2(migrated, submission_id=17)


def test_v2_defaults_versions_and_two_phase_scope_identity():
    minimal = migrate_to_cpr_v2({"schema_version": "ai-reader-entry-evidence", "contract_version": "2"})
    assert minimal["measurements"] == minimal["source_locators"] == minimal["experiments"] == []
    legacy = envelope(contexts=[{"source_pages": [3]}])
    assert migrate_to_cpr_v2(legacy, submission_id=17) == migrate_to_cpr_v2(migrate_to_cpr_v2(legacy), submission_id=17)
    with pytest.raises(ValueError, match="schema"):
        migrate_to_cpr_v2({"schema_version": "ai-reader-result"})
    with pytest.raises(ValueError, match="Unsupported"):
        migrate_to_cpr_v2({"schema_version": "ai-reader-entry-evidence", "contract_version": "99"})
