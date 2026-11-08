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


def runtime(kind="text"):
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


def graph_snapshot():
    from services.data_association.providers import GraphSnapshot
    nodes = {
        "variant:6:variant-1": {"node_id": "variant:6:variant-1", "node_type": "evidence_variant",
            "payload": {"entry_id": "entry-1", "evidence_variant_id": "variant-1"}},
        "gene:1": {"node_id": "gene:1", "node_type": "gene",
            "payload": {"namespace": "ncbi", "canonical_id": "1234"}},
        "taxon:1": {"node_id": "taxon:1", "node_type": "taxon",
            "payload": {"namespace": "ncbi_taxonomy", "canonical_id": "10090"}},
        "outcome:1": {"node_id": "outcome:1", "node_type": "outcome",
            "payload": {"logical_field": "mortality", "value": 85.0, "unit": "%"}},
        "source:1": {"node_id": "source:1", "node_type": "source", "payload": {}},
    }
    edges = (
        {"edge_id": "e1", "subject_id": "variant:6:variant-1",
         "predicate": "VARIANT_TARGETS_GENE", "object_id": "gene:1"},
        {"edge_id": "e2", "subject_id": "variant:6:variant-1",
         "predicate": "VARIANT_TARGETS_PEST", "object_id": "taxon:1"},
        {"edge_id": "e3", "subject_id": "variant:6:variant-1",
         "predicate": "VARIANT_REPORTS_OUTCOME", "object_id": "outcome:1"},
        {"edge_id": "e4", "subject_id": "variant:6:variant-1",
         "predicate": "VARIANT_SUPPORTED_BY", "object_id": "source:1"},
    )
    return GraphSnapshot(nodes=nodes, edges=edges, sources={})


def reader_context():
    material = Material(id="paper", kind="paper", source={"submission_id": 6},
        content_hash="h", normalized={"reader_entities": {"submission_id": 6, "rows": [{
            "entry_id": "entry-1", "evidence_variant_id": "variant-1",
            "record": {"Target Gene": "NlthrS"}, "source_pages": [2]}]}})
    snapshot = InputSnapshot(workspace_id="w", report_id="r", revision=1, materials=[material])
    return AnalysisRuntime(snapshot=snapshot, owner_session_id="owner",
                           authorized_submission_ids=(6,), material_reader=lambda c, mid: material)


def test_reader_record_carries_only_its_published_relations():
    from services.ai_assistant.workbench_tools import _materials
    from services.ai_assistant.workbench_tool_contracts import MaterialEvidenceParams

    facts = _materials(MaterialEvidenceParams(material_ids=["paper"]), reader_context(), graph_snapshot())
    row = facts["rows"][0]
    assert row["subject_ref"] == {"object_type": "evidence_variant", "object_id": "variant:6:variant-1"}
    assert {relation["relation"] for relation in row["relations"]} == {
        "VARIANT_TARGETS_GENE", "VARIANT_TARGETS_PEST", "VARIANT_REPORTS_OUTCOME"}
    assert all(relation["claim_type"] == "reported_result" for relation in row["relations"])
    assert all(relation["source_label"] and relation["target_label"] for relation in row["relations"])


def test_reader_record_without_a_published_graph_stays_citable():
    from services.ai_assistant.workbench_tools import _materials
    from services.ai_assistant.workbench_tool_contracts import MaterialEvidenceParams

    facts = _materials(MaterialEvidenceParams(material_ids=["paper"]), reader_context())
    row = facts["rows"][0]
    assert row["relations"] == []
    assert any("published fact graph" in line for line in row["limitations"])


def test_executor_loads_the_published_graph_only_for_authorized_papers(monkeypatch, catalog):
    captured = {}
    class FakeProvider:
        def __init__(self, conn, *, authorized_submission_ids, include_public_records=True):
            captured.update(ids=tuple(authorized_submission_ids), public=include_public_records)
        def load(self):
            return graph_snapshot()
    monkeypatch.setattr("services.data_association.providers.PublishedGraphProvider", FakeProvider)
    class Connection:
        def close(self):
            captured["closed"] = True

    context = reader_context()
    executor = ToolExecutor(catalog, connection_factory=lambda: (Connection(), 0), analysis_context=context)
    assert executor._workbench_graph_snapshot(context) is not None
    assert captured == {"ids": (6,), "public": False, "closed": True}
    assert ToolExecutor(catalog, analysis_context=runtime())._workbench_graph_snapshot(runtime()) is None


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


def test_registration_keeps_c_facts(catalog):
    assert_tool_spec_coverage()
    for name in ("material_evidence_query", "table_summary"):
        assert TOOL_FACT_MODELS[name] is WorkbenchToolFacts
    catalog.assert_planner_view_is_opaque()


@pytest.mark.parametrize("params", [{"material_ids": ["other"]}, {"material_ids": ["m1"], "unexpected": True},
    {"material_ids": ["m1"], "owner_session_id": "other"}])
def test_material_preflight_rejects_scope_and_shape(catalog, params):
    assert not compile_call(catalog, params=params).allowed


def test_source_scope_is_explicit(catalog):
    result = compile_call(catalog, requirement=task(sources=("database_public",)))
    assert result.allowed
    assert result.diagnostics["workbench_source_note"] == "workbench_source_set_differs_from_task_sources"
    assert compile_call(catalog).semantic_provenance.table_group == "selected_materials"


def test_workbench_tool_collections_have_no_arbitrary_count_ceiling():
    from services.ai_assistant.workbench_tool_contracts import MaterialEvidenceParams

    materials = MaterialEvidenceParams.model_validate({
        "material_ids": [f"m{i}" for i in range(55)],
        "field_concepts": [f"field{i}" for i in range(55)],
        "limit": "450", "offset": "12001",
    })
    assert len(materials.material_ids) == len(materials.field_concepts) == 55
    assert materials.limit == 450 and materials.offset == 12001

def test_table_requires_confirmed_mapping(catalog):
    assert compile_call(catalog, "table_summary", {"material_id": "m1", "operation": "range", "field": "dosage"},
        context=runtime("table"), requirement=task(fields=("dosage",))).allowed
    assert not compile_call(catalog, "table_summary", {"material_id": "m1", "operation": "range", "field": "duration"},
        context=runtime("table"), requirement=task(fields=("duration",))).allowed


def adapter(monkeypatch, result, calls):
    module = types.ModuleType("services.ai_assistant.workbench_tools")
    def execute(call, params, context, evidence_by_id, graph_snapshot=None):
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
