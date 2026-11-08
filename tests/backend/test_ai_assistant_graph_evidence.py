"""Public graph authority and the complete Compiler → Judge → Composer path."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from schema_service import _SEARCH_COLUMN_TEMPLATES
from services.data_association.fixtures import mock_graphs
from services.ai_assistant.answer_packet import build_answer_packet, evidence_uses_from_judge
from services.ai_assistant.catalog import EvidenceCatalog
from services.ai_assistant.compiler import ToolCallCompiler
from services.ai_assistant.contracts import GraphEvidenceParams, SessionState, Task, ToolCall, ToolIntent
from services.ai_assistant.executor import ToolExecutor
from services.ai_assistant.judge import Judge
from services.ai_assistant.tool_specs import TOOL_SPEC_REGISTRY
from services.ai_assistant.workflow import AssistantWorkflow


def catalog():
    return EvidenceCatalog(table_columns={
        table: [str(column["key"]) for column in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }, strict_registry=False)


def arguments(**overrides):
    return {"anchor_refs": [{"object_type": "gene", "object_id": "gene:1"}],
            "path_template_id": "variant_to_records_v1", "target_type": "database_record", **overrides}


def task():
    return Task.model_validate({"id": "q1", "question": "Show public GeneA graph evidence.", "goal": "Show evidence.",
                               "requirements": {"answer_requirements": [{"kind": "record_set", "field_concepts": ["target_gene"]}]}})


def compile_query(raw):
    return ToolCallCompiler(catalog()).compile_intent(
        ToolIntent(id="graph", task_id="q1", tool="graph_evidence_query", argument_intent=raw),
        tasks={"q1": task()}, evidence=[], intent_evidence_ids={},
    )


@pytest.mark.parametrize("override", [
    {"sql": "SELECT * FROM reader_submissions"}, {"cypher": "MATCH (n) RETURN n"},
    {"path": ["arbitrary", "edge"]}, {"path_template_id": "MATCH (n) RETURN n"},
    {"table_group": "spray_induced_records"}, {"table_group": "reader"},
    {"workspace_id": "private"}, {"run_id": "private"}, {"authorized_submission_ids": [1]},
    {"include_public_records": False}, {"strategy": "step"}, {"target_type": "hypothesis"},
    {"anchor_refs": [{"object_type": "research_state", "object_id": "private"}]},
    {"anchor_refs": [{"object_type": "gene", "object_id": "gene:1", "sql": "SELECT 1"}]},
    {"scope": [{"field_concept": "private_source_window", "operator": "eq", "value": "x"}]},
    {"scope": [{"field_concept": "target_gene", "operator": "eq", "value": {"sql": "SELECT 1"}}]},
    {"scope": [{"field_concept": "target_gene", "operator": "eq", "value_from_evidence": {"evidence_id": "e1", "path": "rows.0"}}]},
    {"scope": [{"field_concept": "target_gene", "operator": "in", "value": []}]},
    {"scope": [{"field_concept": "dosage", "operator": "gte", "value": "NaN"}]},
    {"anchor_operator": "union"}, {"target_type": "outcome"},
])
def test_compiler_rejects_unregistered_arguments(override):
    result = compile_query(arguments(**override))
    assert not result.allowed
    assert result.reason_code == "compiler_invalid_graph_arguments"
    assert "SELECT" not in result.reason_code and "MATCH" not in result.reason_code


def test_frozen_graph_model_and_catalog_share_registered_b_paths():
    from services.data_association.planner import PATH_TEMPLATE_REGISTRY
    parsed = GraphEvidenceParams.model_validate(arguments())
    with pytest.raises(ValidationError):
        parsed.table_group = "reader"
    with pytest.raises(ValidationError):
        parsed.anchor_refs[0].object_id = "private"
    compiled = compile_query(arguments())
    assert compiled.allowed and compiled.semantic_provenance.operation == "graph_evidence"
    assert compiled.call.validated_params() == parsed
    assert set(catalog().graph_query_contract()["path_templates"]) == set(PATH_TEMPLATE_REGISTRY)
    assert TOOL_SPEC_REGISTRY.output_slot("graph_evidence_query", "evidence_units").path == "expansion.evidence_units"
    catalog().assert_planner_view_is_opaque()


def test_graph_query_pagination_and_anchor_lists_are_normalized_without_caps():
    anchors = [{"object_type": "gene", "object_id": f"gene:{i}"} for i in range(55)]
    result = compile_query(arguments(anchor_refs=anchors, limit="450", offset=12001))
    assert result.allowed, result.reason_code
    assert result.call.params["limit"] == 450
    assert result.call.params["offset"] == 12001
    assert len(result.call.params["anchor_refs"]) == 55


def test_page_rows_metadata_is_repaired_from_the_actual_rows():
    from services.ai_assistant.contracts import PageRowsFacts

    facts = PageRowsFacts.model_validate({
        "row_count": 99, "returned_count": 90, "total_count": 1,
        "limit": 250, "offset": 30, "has_more": False, "is_truncated": False,
        "rows": [{"id": 1}, {"id": 2}],
    })
    assert facts.row_count == facts.returned_count == 2
    assert facts.total_count == 32
    assert facts.limit == 250 and facts.offset == 30
    assert facts.has_more is False and facts.is_truncated is True


class PublishedConnection:
    def __init__(self, graphs):
        self.graphs, self.queries, self.closed = graphs, [], False

    def execute(self, sql, params):
        self.queries.append((sql, params))
        assert params == ([], True), "Assistant must never authorize Reader submissions"
        assert "fact_graph_publications" in sql
        return self

    def fetchall(self):
        # Deliberately include unauthorized Reader list entries to verify the
        # provider's second ownership check on the loaded publication.
        return [{"scope_key": graph["scope_key"]} for graph in self.graphs]

    def close(self):
        self.closed = True


@pytest.fixture
def executor(monkeypatch):
    from backend_operator import fact_graph_repository
    graphs = mock_graphs()
    by_scope = {graph["scope_key"]: graph for graph in graphs}
    monkeypatch.setattr(fact_graph_repository, "load_published_graph", lambda conn, *, scope_key: by_scope[scope_key])
    connection = PublishedConnection(graphs)
    return ToolExecutor(catalog(), connection_factory=lambda: (connection, 0)), connection


def execute(executor, raw=None):
    engine, _ = executor
    compiled = compile_query(raw or arguments())
    assert compiled.allowed
    return engine.execute_many(compiled.call, round_number=1, evidence_id="req:e1",
                               semantic_provenance=compiled.semantic_provenance)[0]


def test_real_executor_reads_only_published_public_rows_and_freezes_nested_facts(executor):
    item = execute(executor)
    assert item.status == "ok"
    assert item.facts["returned_count"] == 5
    assert set(item.executed_tables) == {"sigs", "higs", "migs", "vigs", "others"}
    units = item.facts["expansion"]["evidence_units"]
    assert {u["subject_ref"]["object_id"] for u in units} == {f"record:{name}:1" for name in item.executed_tables}
    assert all(source["source_type"] == "database_row" for unit in units for source in unit["source_details"])
    assert "Relative mRNA level was 0.25" not in item.model_dump_json()
    assert executor[1].closed
    with pytest.raises(TypeError):
        item.facts["returned_count"] = 0
    with pytest.raises(TypeError):
        units.append({})
    with pytest.raises(TypeError):
        units[0]["logical_record"]["target_gene"] = "invented"
    with pytest.raises(TypeError):
        item.facts["rows"][0]["source_details"][0]["source_type"] = "paper"
    restored = type(item).model_validate_json(item.model_dump_json())
    with pytest.raises(TypeError):
        restored.facts["rows"].clear()


def test_graph_expansion_keeps_the_typed_relations_it_walked(executor):
    item = execute(executor)
    relations = [relation for row in item.facts["rows"] for relation in row["relations"]]
    assert len(relations) == 5
    assert {relation["relation"] for relation in relations} == {"RECORD_HAS_GENE"}
    assert {relation["claim_type"] for relation in relations} == {"reported_result"}
    assert {relation["source"]["object_id"] for relation in relations} == {
        f"record:{name}:1" for name in item.executed_tables}
    assert {relation["target"]["object_id"] for relation in relations} == {"gene:1"}
    assert all(relation["source_label"] and relation["target_label"] for relation in relations)


def test_private_reader_anchor_cannot_be_queried(executor):
    item = execute(executor, arguments(anchor_refs=[{"object_type": "paper_entry", "object_id": "entry:1"}],
                                      target_type="evidence_variant", path_template_id="entry_to_variants_v1"))
    assert item.status == "failed"
    assert item.reason_code == "anchor_not_accessible"
    assert not item.is_valid and not item.facts


def test_mock_public_provider_requires_public_record_without_submission_owner():
    from services.data_association.providers import MockGraphProvider
    graphs = mock_graphs()
    forged = next(graph for graph in graphs if graph["origin"] == "database_row").copy()
    forged["submission_id"] = 999
    assert not any(node["node_id"] == "record:sigs:1" for node in MockGraphProvider(graphs=[forged], authorized_submission_ids=()).load().nodes.values())


def test_empty_page_retains_graph_total_and_closes_connection(executor):
    item = execute(executor, arguments(offset=100))
    assert item.status == "page_out_of_range"
    assert item.facts["returned_count"] == 0 and item.facts["total_count"] == 5
    assert executor[1].closed


def test_graph_unit_count_cannot_satisfy_database_count_requirement(executor):
    from services.ai_assistant.contracts import TaskRequirementContract
    from services.ai_assistant.evidence_requirement_coverage import evaluate_task_requirements
    item = execute(executor)
    evaluation = evaluate_task_requirements(
        TaskRequirementContract.model_validate({"answer_requirements": [{"kind": "count"}]}),
        [item], task_id="q1",
    )
    assert not evaluation.enough
    assert evaluation.accepted_evidence_ids == ()


def test_judge_rejection_prevents_graph_facts_entering_composer_packet(executor):
    item = execute(executor)
    before = item.model_dump_json()
    def llm(purpose, messages):
        return {"tasks": [{"task_id": "q1", "enough": False, "accepted_evidence_ids": [],
                           "rejected_evidence": [{"evidence_id": item.id, "reason_code": "wrong_question_part"}],
                           "missing_question_parts": ["different evidence required"]}]}
    judged, _ = Judge(llm).run({"allowed_answer_evidence_ids_by_task": {"q1": [item.id]}})
    packet = build_answer_packet(question=task().question, tasks={"q1": task()}, evidence=[item],
                                 uses=evidence_uses_from_judge([item], judged))
    assert packet.facts == ()
    assert item.model_dump_json() == before


def test_full_workflow_graph_evidence_reaches_real_judge_and_composer(executor):
    messages_by_stage = {}
    def llm(purpose, messages):
        messages_by_stage[purpose] = messages
        if purpose == "planner":
            return {"tasks": [task().model_dump(mode="json")], "tool_intents": [
                {"id": "graph", "task_id": "q1", "tool": "graph_evidence_query", "argument_intent": arguments()}]}
        if purpose == "judge":
            return {"tasks": [{"task_id": "q1", "enough": True, "accepted_evidence_ids": ["req:e1"]}]}
        if purpose == "composer":
            packet = json.loads(messages[1]["content"])["answer_packet"]
            assert packet["facts"][0]["value"]["count_unit"] == "evidence_unit"
            assert all(fact["evidence_id"] == "req:e1" for fact in packet["facts"])
            return {"answer": "Published public evidence includes GeneA.",
                    "claims": [{"claim": "Published public evidence includes GeneA.", "evidence_ids": ["req:e1"]}],
                    "limitations": ["Only the published public graph was queried."], "confidence": "medium"}
        if purpose == "followup":
            return {"followup_suggestions": []}
        raise AssertionError(purpose)
    result = AssistantWorkflow(llm_call=llm, catalog=catalog(), executor=executor[0], max_rounds=1).run(
        task().question, request_id="req", session_state=SessionState(session_id="req"))
    assert result.terminal == "answer"
    assert result.judge.accepted_evidence_ids == ("req:e1",)
    assert {"planner", "judge", "composer"}.issubset(messages_by_stage)
    assert "graph_evidence_query" in str(messages_by_stage["judge"])
    assert result.evidence[0].facts["expansion"]["status"] == "ok"
