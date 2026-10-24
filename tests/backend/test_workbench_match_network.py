"""Focused contract tests for the paper-to-database match overview."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from services.workbench import match_network
from services.workbench.match_network import build_match_network, load_public_candidates
from services.workbench.service import WorkbenchService


def reader_entry(data):
    return {
        "evidence_unit_id": "paper-unit-1",
        "source_kind": "reader",
        "subject_ref": {"object_type": "evidence_variant", "object_id": "variant-1"},
        "content": {"data": data},
    }


def candidate(identifier, values):
    return {"id": identifier, "label": identifier, "database_ref": {"table": "sigs", "row_id": "1"}, "values": values}


def test_match_network_moves_one_reader_record_through_all_four_categories():
    result = build_match_network(reader_entry({
        "sequence": "ACGTACGT", "Target Gene": "GeneA", "Target Pest": "Pest A",
        "Application Method": "spray",
    }), [candidate("sigs:1", {
        "RNA Pesticide sequence": "ACGTACGT", "Target Gene": "GeneA", "Target Pest": "Pest A",
        "Application Method": "spray",
    })])
    assert result["source_evidence_unit_id"] == "paper-unit-1"
    assert result["total_candidates"] == 1
    assert result["candidates"][0]["matched_categories"] == ["sequence", "gene", "pest", "delivery"]
    assert result["candidates"][0]["match_count"] == 4


def test_match_network_does_not_turn_missing_or_unmatched_fields_into_lines():
    result = build_match_network(reader_entry({"Target Gene": "GeneA"}), [candidate("sigs:1", {
        "Target Gene": "DifferentGene", "Target Pest": "Pest A",
    })])
    assert result["candidates"] == []


def test_sequence_matching_checks_later_candidates_and_long_sequences_without_alignment_truncation():
    sequence = 'ACGU' * 600
    peers = [candidate(f'sigs:{i}', {'RNA Pesticide sequence': 'N/A'}) for i in range(120)]
    peers.append(candidate('sigs:last', {'RNA Pesticide sequence': 'AA' + sequence.replace('U', 'T') + 'AA'}))
    result = build_match_network(reader_entry({'sequence': sequence.lower()}), peers)
    assert [item['id'] for item in result['candidates']] == ['sigs:last']
    assert result['candidates'][0]['matches'][0]['details']['coverage'] == 100


def test_match_network_rejects_non_reader_evidence():
    entry = reader_entry({"Target Gene": "GeneA"})
    entry["source_kind"] = "database"
    try:
        build_match_network(entry, [])
    except ValueError as error:
        assert "Reader" in str(error)
    else:
        raise AssertionError("non-Reader evidence must be rejected")


def test_service_uses_the_report_evidence_unit_instead_of_client_fields():
    entry = reader_entry({"Target Gene": "GeneA"})
    class Repository:
        def get_report(self, owner, workspace_id, report_id):
            assert (owner, workspace_id, report_id) == ("owner", "workspace", "report")
            return {"status": "completed", "report": {"report": {"evidence_index": {"paper-unit-1": entry}}}}

    service = WorkbenchService(repository=Repository(), match_candidate_loader=lambda: [candidate("sigs:1", {"Target Gene": "GeneA"})])
    result = service.get_match_network("owner", "workspace", "report", "paper-unit-1")
    assert result["source_evidence_unit_id"] == "paper-unit-1"
    assert result["candidates"][0]["id"] == "sigs:1"


def test_paper_pest_uses_entity_record_lookup_once_and_validates_current_raw_value(monkeypatch):
    calls = []

    class Index:
        def lookup_database_records(self, value):
            calls.append(value)
            return [{"table": "sigs", "row_id": "201", "raw_value": "Tuta absoluta"}]

    monkeypatch.setattr(match_network, "get_shared_entity_index", lambda: Index())
    paper = reader_entry({"Target Pest": "番茄潜叶蛾"})
    matched = candidate("sigs:201", {"Target Pest": "Tuta absoluta"})
    matched["database_ref"]["row_id"] = "201"
    changed = candidate("sigs:202", {"Target Pest": "Tuta absoluta"})
    changed["database_ref"]["row_id"] = "202"
    result = build_match_network(paper, [matched, changed])

    assert calls == ["番茄潜叶蛾"]
    assert [item["id"] for item in result["candidates"]] == ["sigs:201"]
    assert result["candidates"][0]["matches"][2]["method"] == "normalized"

    matched["values"]["Target Pest"] = "Different species"
    assert build_match_network(paper, [matched])["candidates"] == []


def test_pest_raw_name_exact_match_remains_available_without_index_hit(monkeypatch):
    class Index:
        def lookup_database_records(self, value):
            return []

    monkeypatch.setattr(match_network, "get_shared_entity_index", lambda: Index())
    result = build_match_network(reader_entry({"Target Pest": "Unindexed pest"}),
                                 [candidate("sigs:1", {"Target Pest": "unindexed pest"})])
    assert result["candidates"][0]["matched_categories"] == ["pest"]
    assert result["candidates"][0]["matches"][2]["method"] == "direct"


def test_candidate_loader_includes_indexed_rows_outside_baseline_limit(monkeypatch):
    class Connection:
        def execute(self, sql, params):
            if '"sigs"' not in sql:
                self.rows = []
                return self
            if "WHERE row_id" in sql:
                assert params == (["201"],)
            self.rows = ([{"row_id": 201, "Target Pest": "Tuta absoluta"}]
                         if "WHERE row_id" in sql else [{"row_id": 1, "Target Pest": "Other pest"}])
            return self

        def fetchall(self):
            return getattr(self, "rows", [])

    import database
    monkeypatch.setattr(database, "get_table_columns", lambda conn, table: ["row_id", "Target Pest"])
    rows = load_public_candidates(Connection(), limit_per_table=1,
                                  pest_references=[{"table": "sigs", "row_id": "201"}])
    assert {item["id"] for item in rows} >= {"sigs:1", "sigs:201"}
