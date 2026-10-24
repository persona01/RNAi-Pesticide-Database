"""Workbench compiler and executor boundaries use C's evidence contract."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from schema_service import _SEARCH_COLUMN_TEMPLATES
from services.ai_assistant.catalog import EvidenceCatalog
from services.ai_assistant.compiler import ToolCallCompiler
from services.ai_assistant.contracts import EvidenceItem, EvidenceLineage, Task, ToolIntent, TOOL_FACT_MODELS
from services.ai_assistant.executor import ToolExecutor
from services.ai_assistant.evidence_requirement_coverage import evaluate_task_requirements
from services.ai_assistant.tool_specs import assert_tool_spec_coverage
from services.workbench.contracts import WorkbenchToolFacts, Material, InputSnapshot
from services.workbench.service import AnalysisRuntime


@pytest.fixture
def catalog():
    return EvidenceCatalog(table_columns={
        t: [str(c["key"]) for c in cols] for t, cols in _SEARCH_COLUMN_TEMPLATES.items()
    }, strict_registry=False)


def runtime(kind="sequence"):
    material = Material(id="m1", kind=kind, source={}, content_hash="v1",
                        normalized={"column_mapping": {"dosage": "Dose"}})
    return AnalysisRuntime(snapshot=InputSnapshot(workspace_id="w1", report_id="r1",
        revision=0, materials=(material,)), owner_session_id="owner")


def test_persisted_reader_fields_and_snapshot_provenance_reach_report():
    from services.ai_assistant.workbench_tools import _materials
    from services.ai_assistant.workbench_tool_contracts import MaterialEvidenceParams
    from services.ai_assistant.answer_packet import build_answer_packet
    from services.ai_assistant.contracts import EvidenceUse
    from services.workbench.evidence_index import build_evidence_index

    material = Material(id="paper", kind="paper", source={"submission_id": 6},
        content_hash="frozen-input-hash", normalized={"result_version": "2026-09-14T16:22:38Z",
        "reader_entities": {"submission_id": 6, "rows": [{"entry_id": "entry-1",
            "evidence_variant_id": "variant-1", "record": {"Target Gene": "NlthrS", "Dosage": "150 ng"},
            "source_pages": [2], "validation_status": "needs_review"}]}})
    snapshot = InputSnapshot(workspace_id="w", report_id="r", revision=1, materials=[material])
    context = AnalysisRuntime(snapshot=snapshot, owner_session_id="owner", material_reader=lambda c, mid: material)
    facts = _materials(MaterialEvidenceParams(material_ids=["paper"], field_concepts=["target_gene", "dosage", "duration"]), context)
    row = facts["rows"][0]
    assert row["data"] == {"target_gene": "NlthrS", "dosage": "150 ng"}
    assert "Requested field not present: duration" in row["limitations"]
    assert row["material_hashes"] == {"paper": material.content_hash}
    assert row["material_version"] == material.normalized["result_version"]
    from services.ai_assistant.workbench_tool_contracts import validate_workbench_result
    params = MaterialEvidenceParams(material_ids=["paper"], field_concepts=["target_gene", "dosage", "duration"])
    validate_workbench_result("material_evidence_query", params, facts, context)
    item = EvidenceItem(id="r:e1", round=1, tool="material_evidence_query",kind="content_evidence",
        status="ok",facts=facts,summary="Reader",lineage=EvidenceLineage(task_id="t1",tool_call_id="c1"))
    packet = build_answer_packet(question="",tasks={"t1":task()},evidence=[item],
        uses=[EvidenceUse(evidence_id=item.id, task_id="t1", role="answer", disposition="accepted")],report_mode=True)
    index = build_evidence_index(packet,snapshot)
    assert index[row["evidence_unit_id"]].source_locators[0]["page"] == 2


def test_report_packet_preserves_reader_numeric_text_without_bare_number_projection():
    from services.ai_assistant.answer_packet import build_answer_packet
    from services.ai_assistant.contracts import EvidenceUse

    item = EvidenceItem(id="r:e1", round=1, tool="material_evidence_query",
        kind="content_evidence", status="ok", summary="Reader result",
        facts=facts(source="reader", data={
            "phenotypic_result": "85.6% nymph mortality in 10 days",
            "dosage": "approximately 150 ng dsRNA per nymph",
            "notes": "three fragments were discussed",
        }).model_dump(mode="json"),
        lineage=EvidenceLineage(task_id="t1", tool_call_id="c1"))
    packet = build_answer_packet(question="", tasks={"t1": task()}, evidence=[item],
        uses=[EvidenceUse(evidence_id=item.id, task_id="t1", role="answer", disposition="accepted")],
        report_mode=True)

    projections = [fact for fact in packet.facts if fact.metadata.get("projection_only")]
    assert projections == []
    row = next(fact for fact in packet.facts if fact.kind == "row")
    assert row.value["data"]["phenotypic_result"] == "85.6% nymph mortality in 10 days"




def task(kind="record_set", sources=("selected_materials",), fields=()):
    return Task.model_validate({"id": "t1", "question": "Inspect selected inputs", "goal": "Inspect",
        "requirements": {"answer_requirements": [
            {"kind": kind, "source_sets": sources, "field_concepts": fields}]}})


def compile_call(catalog, tool="material_evidence_query", params=None, context=None, evidence=(), requirement=None):
    return ToolCallCompiler(catalog, analysis_context=context or runtime()).compile_intent(
        ToolIntent(id="i1", task_id="t1", tool=tool, argument_intent=params or {"material_ids": ["m1"]}),
        tasks={"t1": requirement or task()}, evidence=list(evidence), intent_evidence_ids={})


def facts(source="user_material", data=None):
    return WorkbenchToolFacts(rows=[{"evidence_unit_id": "u1", "source_kind": source,
        "material_ids": ["m1"], "material_version": "v1", "data": data or {"sequence": "ACGT"}}],
        total_count=1, returned_count=1)


def sequence_evidence(source="user_material", evidence_id="r1:e1"):
    return EvidenceItem(id=evidence_id, round=1, tool="material_evidence_query",
        kind="content_evidence", status="ok",
        facts=facts(source).model_dump(mode="json"), source_params={"material_ids": ["m1"]},
        summary="sequence", lineage=EvidenceLineage(task_id="t1", tool_call_id="old"))


def test_registration_keeps_c_facts(catalog):
    assert_tool_spec_coverage()
    for name in ("material_evidence_query", "table_summary", "sequence_similarity_search"):
        assert TOOL_FACT_MODELS[name] is WorkbenchToolFacts
    catalog.assert_planner_view_is_opaque()


@pytest.mark.parametrize("params", [{"material_ids": ["other"]}, {"material_ids": ["m1"], "unexpected": True},
    {"material_ids": ["m1"], "owner_session_id": "other"}])
def test_material_preflight_rejects_scope_and_shape(catalog, params):
    assert not compile_call(catalog, params=params).allowed


def test_source_scope_is_explicit(catalog):
    result = compile_call(catalog, requirement=task(sources=("database_public",)))
    assert result.allowed
    assert result.diagnostics["workbench_source_note"] == "resolved_tool_source_differs_from_task_sources"
    assert compile_call(catalog).semantic_provenance.table_group == "selected_materials"


def test_workbench_tool_collections_have_no_arbitrary_count_ceiling():
    from services.ai_assistant.workbench_tool_contracts import (
        CandidateEvidenceRef, MaterialEvidenceParams, SequenceSimilarityParams,
    )

    materials = MaterialEvidenceParams.model_validate({
        "material_ids": [f"m{i}" for i in range(55)],
        "field_concepts": [f"field{i}" for i in range(55)],
        "limit": "450", "offset": "12001",
    })
    candidates = SequenceSimilarityParams.model_validate({
        "query_evidence_id": "e1", "query_unit_id": "u1",
        "candidate_refs": [
            CandidateEvidenceRef(evidence_id=f"e{i}", evidence_unit_id=f"u{i}")
            for i in range(105)
        ], "limit": "450",
    })
    assert len(materials.material_ids) == len(materials.field_concepts) == 55
    assert materials.limit == 450 and materials.offset == 12001
    assert len(candidates.candidate_refs) == 105 and candidates.limit == 450


@pytest.mark.parametrize("source,kind", [("user_material", "sequence"), ("reader", "paper")])
def test_nested_sequence_refs_include_reader(catalog, source, kind):
    item = sequence_evidence(source)
    result = compile_call(catalog, "sequence_similarity_search",
        {"query_evidence_id": item.id, "query_unit_id": "u1",
         "candidate_refs": [{"evidence_id": item.id, "evidence_unit_id": "u1"}]},
        context=runtime(kind), evidence=[item])
    assert result.allowed, result.reason_code


def test_cross_report_sequence_rejected(catalog):
    item = sequence_evidence(evidence_id="other:e1")
    result = compile_call(catalog, "sequence_similarity_search",
        {"query_evidence_id": item.id, "query_unit_id": "u1", "table_group": "all_rnai_tables"},
        evidence=[item], requirement=task(sources=("database_public",)))
    assert not result.allowed
    assert result.reason_code == "workbench_invalid_evidence_reference"


def test_table_requires_confirmed_mapping(catalog):
    assert compile_call(catalog, "table_summary", {"material_id": "m1", "operation": "range", "field": "dosage"},
        context=runtime("table"), requirement=task(fields=("dosage",))).allowed
    assert not compile_call(catalog, "table_summary", {"material_id": "m1", "operation": "range", "field": "duration"},
        context=runtime("table"), requirement=task(fields=("duration",))).allowed


def adapter(monkeypatch, result, calls):
    module = types.ModuleType("services.ai_assistant.workbench_tools")
    def execute(call, params, context, evidence_by_id):
        calls.append((params, context, evidence_by_id))
        return result
    module.execute_workbench_tool = execute
    monkeypatch.setitem(sys.modules, module.__name__, module)


def test_executor_freezes_c_rows_and_no_database_coverage(catalog, monkeypatch):
    calls = []
    adapter(monkeypatch, facts(), calls)
    compiled = compile_call(catalog)
    item = ToolExecutor(catalog, analysis_context=runtime()).execute_many(
        compiled.call, round_number=1, evidence_id="r1:e2",
        semantic_provenance=compiled.semantic_provenance)[0]
    assert item.status == "ok" and calls
    assert item.executed_tables == ()
    with pytest.raises(TypeError):
        item.facts["rows"][0]["data"]["sequence"] = "TTTT"
    assert evaluate_task_requirements(task().requirements, [item]).enough
    assert not evaluate_task_requirements(task(sources=("database_public",)).requirements, [item]).enough
    assert not evaluate_task_requirements(task(kind="count").requirements, [item]).enough


def test_execution_rechecks_selected_owner_scope(catalog, monkeypatch):
    calls = []
    adapter(monkeypatch, facts(), calls)
    compiled = compile_call(catalog)
    empty = AnalysisRuntime(snapshot=InputSnapshot(workspace_id="w1", report_id="r1", revision=1),
                            owner_session_id="other")
    item = ToolExecutor(catalog).execute(compiled.call, round_number=1,
        evidence_id="r1:e2", analysis_context=empty, evidence_by_id={})
    assert item.status == "failed" and not calls


def test_executor_rejects_non_c_facts(catalog, monkeypatch):
    calls = []
    malformed = facts().model_dump(mode="json")
    malformed["source_domain"] = "selected_materials"
    adapter(monkeypatch, malformed, calls)
    item = ToolExecutor(catalog, analysis_context=runtime()).execute(
        compile_call(catalog).call, round_number=1, evidence_id="r1:e2")
    assert item.reason_code == "tool_contract_violation"


def test_per_call_context_does_not_leak_between_runs(catalog):
    compiler = ToolCallCompiler(catalog)
    intent = ToolIntent(id="i1", task_id="t1", tool="material_evidence_query",
                        argument_intent={"material_ids": ["m1"]})
    kwargs = dict(tasks={"t1": task()}, evidence=[], intent_evidence_ids={})
    assert compiler.compile_intents((intent,), analysis_context=runtime(), **kwargs)[0].allowed
    assert not compiler.compile_intents((intent,), **kwargs)[0].allowed
    assert compiler.analysis_context is None


def test_report_mode_accepts_declared_supporting_fields(catalog):
    requirement = task(fields=("target_gene",))
    context = runtime()
    intent = ToolIntent(id="i1", task_id="t1", tool="material_evidence_query",
                        argument_intent={"material_ids": ["m1"],
                                         "field_concepts": ["target_gene", "dosage"]})
    result = ToolCallCompiler(catalog).compile_intent(
        intent, tasks={"t1": requirement}, evidence=[], intent_evidence_ids={},
        analysis_context=context)
    assert result.allowed, result.reason_code
    assert result.call.params["field_concepts"] == ["target_gene", "dosage"]


def test_report_mode_allows_retrieval_for_boundary_task(catalog):
    requirement = task(kind="boundary_response", sources=("database_public",))
    context = runtime()
    intent = ToolIntent(id="i1", task_id="t1", tool="rows_by_filters",
                        argument_intent={"field_concepts": ["target_gene"]})
    result = ToolCallCompiler(catalog).compile_intent(
        intent, tasks={"t1": requirement}, evidence=[], intent_evidence_ids={},
        analysis_context=context)
    assert result.allowed, result.reason_code


def test_table_count_is_not_page_count(catalog, monkeypatch):
    calls = []
    adapter(monkeypatch, facts("computation", {"count": 12}), calls)
    context = runtime("table")
    required = task(kind="count")
    compiled = compile_call(catalog, "table_summary", {"material_id": "m1", "operation": "count"},
                            context=context, requirement=required)
    assert compiled.allowed, compiled.reason_code
    item = ToolExecutor(catalog, analysis_context=context).execute(
        compiled.call, round_number=1, evidence_id="r1:count")
    assert item.status == "ok"
    assert evaluate_task_requirements(required.requirements, [item]).enough
    assert item.facts["rows"][0]["data"]["count"] == 12


def test_one_source_does_not_cover_two(catalog, monkeypatch):
    adapter(monkeypatch, facts(), [])
    compiled = compile_call(catalog)
    item = ToolExecutor(catalog, analysis_context=runtime()).execute(
        compiled.call, round_number=1, evidence_id="r1:e2")
    evaluation = evaluate_task_requirements(
        task(sources=("selected_materials", "database_public")).requirements, [item])
    assert evaluation.coverage == "partial"
