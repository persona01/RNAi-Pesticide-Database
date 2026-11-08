"""One synthetic end-to-end C fixture, without model or database execution."""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from services.ai_assistant.composer import Composer
from services.ai_assistant.contracts import ComposerOutput, JudgeOutput, StageContractError
from services.workbench.contracts import AnalysisReport, PositiveReference, ReportDraft
from services.workbench.report import assemble_report, build_report_artifact, evidence_drawer, render_markdown

spec = importlib.util.spec_from_file_location("workbench_fixture", ROOT / "tests/fixtures/workbench_report/build_fixture.py")
fixture_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_module)


@pytest.fixture
def sample():
    return fixture_module.load_fixture()


def test_five_sections_shared_citations_and_deterministic_graph(sample):
    snapshot, result = sample
    before = result.model_dump_json()
    artifact = build_report_artifact(snapshot, result)
    assert artifact == build_report_artifact(snapshot, result)
    assert result.model_dump_json() == before
    assert len(artifact["sections"]) == 5
    assert artifact["report"]["status"] == "partial"
    assert len(artifact["report"]["positive_references"]) == 1
    assert len(artifact["network"]["edges"]) == 2
    edge = next(e for e in artifact["network"]["edges"] if e["claim_type"] == "computed_relation")
    entry = artifact["evidence"][edge["evidence_unit_ids"][0]]
    assert edge["id"] in entry["edge_ids"]
    assert entry["supported_finding_ids"] == ["finding-2"]
    assert entry["parameters"]["algorithm"] == "Smith-Waterman"
    assert entry["source_locators"][0]["start"] == 1
    assert entry["conditions"]
    assert artifact["markdown"].count("\n## ") == 5


def test_checked_in_fixture_matches_the_real_assembler(sample):
    expected = json.loads((ROOT / "tests/fixtures/workbench_report/artifact.json").read_text(encoding="utf-8"))
    assert build_report_artifact(*sample) == expected


def test_final_report_round_trip_and_bad_index_rejected(sample):
    report = assemble_report(*sample)
    assert AnalysisReport.model_validate_json(report.model_dump_json()) == report
    raw = report.model_dump(mode="json")
    raw["evidence_index"].pop(next(iter(raw["evidence_index"])))
    with pytest.raises(ValueError, match="missing evidence"):
        AnalysisReport.model_validate(raw)


def test_composer_report_mode_is_one_call_and_control_scope_has_no_authority(sample):
    snapshot, result = sample
    calls = []

    def llm(purpose, messages):
        calls.append((purpose, messages))
        return result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})

    output, raw = Composer(llm).run({"report_mode": True,
        "input_snapshot": snapshot.model_dump(mode="json"),
        "answer_packet": result.answer_packet.model_dump(mode="json")})
    assert len(calls) == 1 and calls[0][0] == "composer"
    payload = json.loads(calls[0][1][1]["content"])
    assert "source" not in payload["input_scope"]["materials"][0]
    assert "normalized" not in payload["input_scope"]["materials"][0]
    assert "owner_session_id" not in json.dumps(payload)
    assert output.report == result.answer.report
    assert raw["report"] == result.answer.report.model_dump(mode="json")


def test_report_mode_prompt_keeps_the_json_instruction(sample):
    """The provider rejects response_format=json_object unless the prompt says JSON."""
    snapshot, result = sample
    calls = []

    def llm(purpose, messages):
        calls.append(messages)
        return result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})

    Composer(llm).run({"report_mode": True,
        "input_snapshot": snapshot.model_dump(mode="json"),
        "answer_packet": result.answer_packet.model_dump(mode="json")})
    system = calls[0][0]["content"]
    assert "json" in system.lower()
    assert "OUTPUT_SCHEMA=" in system


def test_composer_receives_only_reportable_units_without_global_numeric_gate(sample):
    snapshot, result = sample
    packet = result.answer_packet
    source = next(fact for fact in packet.facts if fact.metadata.get("evidence_unit_id"))
    projection = source.model_copy(update={
        "id": f"{source.id}:numeric-test",
        "kind": "effect_value",
        "value": 85.6,
        "field_concept": "phenotypic_result",
        "metadata": {**source.metadata, "projection_only": True},
    })
    packet = packet.model_copy(update={"facts": (*packet.facts, projection)})
    captured = {}

    def llm(purpose, messages):
        captured.update(json.loads(messages[1]["content"]))
        return result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})

    Composer(llm).run({"report_mode": True,
        "input_snapshot": snapshot.model_dump(mode="json"),
        "answer_packet": packet.model_dump(mode="json")})
    assert "numeric_evidence_available" not in captured
    assert 'accepted_evidence_ids' not in captured
    assert 'accepted_evidence_unit_ids' not in captured
    assert 'paper_records' in captured
    assert 85.6 not in captured['paper_records']


def test_composer_detects_numeric_tool_facts_without_text_projection(sample):
    snapshot, result = sample
    packet = result.answer_packet
    source = next(fact for fact in packet.facts if fact.metadata.get("evidence_unit_id"))
    numeric_fact = source.model_copy(update={
        "kind": "effect_value",
        "value": {"metric": "relative_mrna_level", "value": 0.35, "unit": "ratio"},
        "field_concept": "relative_mrna_level",
    })
    packet = packet.model_copy(update={
        "facts": tuple(numeric_fact if fact.id == source.id else fact for fact in packet.facts)
    })
    captured = {}

    def llm(purpose, messages):
        captured.update(json.loads(messages[1]["content"]))
        return result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})

    Composer(llm).run({"report_mode": True,
        "input_snapshot": snapshot.model_dump(mode="json"),
        "answer_packet": packet.model_dump(mode="json")})
    assert "numeric_evidence_available" not in captured




@pytest.mark.parametrize("repairable", ["unknown_unit", "missing_claim", "foreign_material", "missing_positive_basis"])
def test_composer_leaves_report_cleanup_to_the_assembler(sample, repairable):
    snapshot, result = sample
    raw = result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})
    packet = result.answer_packet.model_dump(mode="json")
    if repairable == "unknown_unit":
        raw["report"]["findings"][0]["evidence_unit_ids"] = ["not-accepted"]
    elif repairable == "missing_claim":
        raw["claims"] = []
    elif repairable == "foreign_material":
        raw["report"]["findings"][0]["material_ids"] = ["not-selected"]
    else:
        for atom in packet["facts"]:
            if atom["metadata"].get("positive_basis"):
                atom["metadata"]["positive_basis"] = None
    original = deepcopy(raw)
    calls = []
    def llm(*args):
        calls.append(args)
        return raw
    Composer(llm).run({"report_mode": True, "input_snapshot": snapshot.model_dump(mode="json"),
                       "answer_packet": packet})
    assert len(calls) == 1 and raw == original


def test_composer_still_requires_structured_report(sample):
    snapshot, result = sample
    raw = result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})
    raw.pop("report")
    with pytest.raises(StageContractError, match="report mode requires structured report"):
        Composer(lambda *args: raw).run({"report_mode": True,
            "input_snapshot": snapshot.model_dump(mode="json"),
            "answer_packet": result.answer_packet.model_dump(mode="json")})


def test_insufficient_workflow_is_valid_empty_report_with_execution_history(sample):
    snapshot, result = sample
    result = result.model_copy(update={
        "terminal": "insufficient", "answer_packet": None,
        "judge": JudgeOutput.model_validate({"tasks": [{"task_id": "task-1", "enough": False,
            "missing_question_parts": ["No accepted evidence"]}]}),
        "answer": ComposerOutput(answer="Evidence is insufficient", confidence="low"),
    })
    report = assemble_report(snapshot, result)
    assert report.status == "insufficient_evidence"
    assert not report.overview.conclusions and not report.findings
    assert not report.positive_references and not report.implications
    assert not report.evidence_index and not report.network.edges
    assert len(report.methods_and_limits.executed_methods) == 3
    assert report.overview.unresolved_questions
    assert render_markdown(report).count("\n## ") == 5


def test_error_workflow_does_not_become_insufficient_success(sample):
    snapshot, result = sample
    with pytest.raises(ValueError, match="failed workflow"):
        assemble_report(snapshot, result.model_copy(update={"terminal": "error"}))


def test_snapshot_mismatch_rejected(sample):
    snapshot, result = sample
    with pytest.raises(ValueError, match="snapshot"):
        assemble_report(snapshot.model_copy(update={"question": "a different question"}), result)


def test_implication_with_unknown_finding_is_dropped_without_failing_report(sample):
    snapshot, result = sample
    draft = result.answer.report.model_dump(mode="json")
    draft["implications"][0]["finding_ids"] = ["missing-finding"]
    output = result.answer.model_copy(update={"report": ReportDraft.model_validate(draft)})
    report = assemble_report(snapshot, result.model_copy(update={"answer": output}))
    assert report.implications == ()


def test_positive_reference_with_multiple_evidence_units_is_cleaned_per_unit(sample):
    snapshot, result = sample
    raw = result.answer.report.model_dump(mode="json")
    positive = raw["positive_references"][0]
    positive["evidence_unit_ids"] = [
        "fixture:reader:variant-1", "fixture:database:case-1",
    ]
    positive["material_ids"] = ["paper-1"]
    parsed = PositiveReference.model_validate(positive)
    answer = result.answer.model_copy(update={"report": ReportDraft.model_validate(raw)})
    report = assemble_report(snapshot, result.model_copy(update={"answer": answer}))
    assert len(parsed.evidence_unit_ids) == 2
    assert len(report.positive_references) == 1
    assert report.positive_references[0].evidence_unit_ids == ("fixture:database:case-1",)


def test_report_with_no_usable_composer_items_is_marked_insufficient(sample):
    snapshot, result = sample
    draft = result.answer.report.model_copy(update={
        "overview": result.answer.report.overview.model_copy(update={"conclusions": ()}),
        "findings": (), "positive_references": (), "implications": (),
    })
    answer = result.answer.model_copy(update={"report": draft})
    report = assemble_report(snapshot, result.model_copy(update={"answer": answer}))
    assert report.status == "insufficient_evidence"
    assert not report.overview.conclusions and not report.findings
    assert not report.evidence_index


def test_clinical_or_biological_relation_is_not_inferred_from_report_prose(sample):
    snapshot, result = sample
    draft = result.answer.report.model_dump(mode="json")
    draft["findings"][1]["claim_type"] = "hypothesis"
    output = result.answer.model_copy(update={"report": ReportDraft.model_validate(draft)})
    report = assemble_report(snapshot, result.model_copy(update={"answer": output}))
    assert sorted(e.claim_type for e in report.network.edges) == ["computed_relation", "reported_result"]
    assert report.findings[1].claim_type == "hypothesis"


def test_drawer_preserves_original_source_and_is_independent_of_view_selection(sample):
    report = assemble_report(*sample)
    uid = "fixture:database:case-1"
    detail = evidence_drawer(report, uid)
    detail["source_locators"][0]["row_id"] = "local-ui-change"
    assert evidence_drawer(report, uid)["source_locators"][0]["row_id"] == "fixture-1"


@pytest.mark.parametrize("field", ["content_hash", "reader_version", "report_id"])
def test_stale_result_cannot_be_reused_for_changed_snapshot(sample, field):
    snapshot, result = sample
    payload = snapshot.model_dump(mode="json")
    if field == "content_hash":
        payload["materials"][0]["content_hash"] = "changed-content"
    elif field == "reader_version":
        payload["materials"][0]["normalized"]["result_version"] = "changed-version"
    else:
        payload["report_id"] = "a-different-report"
    with pytest.raises(ValueError, match="snapshot"):
        assemble_report(payload, result)


def test_numeric_mismatch_does_not_block_report_when_evidence_reference_is_valid(sample):
    snapshot, result = sample
    output = result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})
    output["report"]["findings"][1]["statement"] = "The alignment identity was 99999."
    output["claims"][1]["claim"] = "The alignment identity was 99999."
    output["claims"] = []
    report = assemble_report(snapshot, result.model_copy(update={"answer": ComposerOutput.model_validate(output)}))
    assert report.findings[1].statement == "The alignment identity was 99999."


def test_real_nested_computation_value_passes_the_existing_numeric_validator(sample):
    snapshot, result = sample
    output = result.answer.model_dump(mode="json", exclude={"used_evidence_ids"})
    output["report"]["findings"][1]["statement"] = "The alignment identity fraction was 0.875."
    output["claims"][1]["claim"] = "The alignment identity fraction was 0.875."
    report = assemble_report(snapshot, result.model_copy(update={"answer": ComposerOutput.model_validate(output)}))
    assert report.findings[1].statement == "The alignment identity fraction was 0.875."


def test_graph_retains_accepted_endpoint_sources_outside_direct_prose_citations(sample):
    snapshot, result = sample
    draft = result.answer.report.model_dump(mode="json")
    draft["findings"] = [draft["findings"][1]]
    draft["positive_references"] = []
    output = ComposerOutput.model_validate({"answer": "Only the computed relation is discussed.",
        "confidence": "low", "claims": [result.answer.claims[1].model_dump(mode="json")], "report": draft})
    report = assemble_report(snapshot, result.model_copy(update={"answer": output}))
    assert "fixture:database:case-1" in report.evidence_index
    assert len(report.network.edges) == 1
    assert report.network.edges[0].claim_type == "computed_relation"


def test_accepted_empty_search_can_report_its_scope_without_scientific_conclusions(sample):
    from services.ai_assistant.contracts import EvidenceItem
    snapshot, result = sample
    item = EvidenceItem.model_validate({"id": "empty", "round": 1, "kind": "empty_evidence",
        "status": "empty", "tool": "material_evidence_query", "summary": "No matching units",
        "facts": {"rows": [], "returned_count": 0, "total_count": 0},
        "lineage": {"task_id": "task-1", "tool_call_id": "empty-call"}})
    result = result.model_copy(update={"evidence": (item,), "answer_packet": None, "terminal": "insufficient",
        "judge": JudgeOutput.model_validate({"tasks": [{"task_id": "task-1", "enough": False,
            "accepted_evidence_ids": ["empty"]}]}),
        "answer": ComposerOutput(answer="The bounded query returned 0 units.", confidence="low",
            claims=({"claim": "The bounded query returned 0 units.", "evidence_ids": ["empty"]},))})
    report = assemble_report(snapshot, result)
    assert report.status == "insufficient_evidence"
    assert report.methods_and_limits.search_results[0]["statement"] == "The bounded query returned 0 units."
    assert not report.findings and not report.positive_references
