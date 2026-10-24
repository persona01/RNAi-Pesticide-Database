"""Focused checks for a sequence record attached to ordinary chat."""
from pathlib import Path
import sys

import pytest
from flask import Flask
from types import SimpleNamespace

BACKEND = str(Path(__file__).resolve().parents[2] / "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from services.workbench.chat_sequences import resolve_chat_sequences
from services.workbench.materials import WorkbenchError, normalize_sequence
from services.ai_assistant.compiler import ToolCallCompiler
from services.ai_assistant.catalog import EvidenceCatalog
from services.ai_assistant.contracts import Task, ToolCall, ToolIntent
from services.ai_assistant.executor import ToolExecutor
from services.ai_assistant.workbench_tools import _materials
from services.ai_assistant.workbench_tool_contracts import MaterialEvidenceParams
from services.sequence_service import sequence_similarity_search
from schema_service import _SEARCH_COLUMN_TEMPLATES
from api import ai_routes
from services import ai_service
from services.contracts import AnswerResponse
from services.ai_assistant.contracts import SessionState


def test_length_estimate_and_user_choice_are_distinct():
    source = {"format": "fasta", "raw_text": ">short\n" + "A" * 21 + "\n>long\n" + "G" * 120,
              "record_types": {"2": "siRNA"}}
    records = normalize_sequence(source)["records"]
    assert [(row["length"], row["length_class"], row["rna_class"], row["class_source"])
            for row in records] == [
                (21, "siRNA", "siRNA", "length_estimate"),
                (120, "dsRNA", "siRNA", "user_selected"),
            ]


def test_unclassified_lengths_and_missing_override_rejected():
    assert normalize_sequence({"raw_text": "A" * 51})["records"][0]["rna_class"] == "unclassified"
    with pytest.raises(WorkbenchError):
        normalize_sequence({"raw_text": "A" * 21, "record_types": {"2": "dsRNA"}})


def test_chat_reference_selects_one_record_and_checks_version():
    source = {"format": "fasta", "raw_text": ">a\n" + "A" * 21 + "\n>b\n" + "G" * 120}
    material = {"id": "m1", "kind": "sequence", "title": "Two sequences", "source": source,
                "content_hash": "version-1", "normalized": normalize_sequence(source)}

    class Service:
        def get_workspace(self, owner, workspace_id):
            assert (owner, workspace_id) == ("owner", "workspace")
            return {"revision": 3, "state": {"materials": [material]}}

    reference = [{"material_id": "m1", "record_id": "2", "content_hash": "version-1"}]
    context = resolve_chat_sequences(Service(), "owner", "workspace", reference, "session:s1")
    assert context.selected_material_ids == ("m1#2",)
    assert context.selected_rna_class == "dsRNA"
    assert context.material_reader(context, "m1#2").normalized["records"][0]["sequence"] == "G" * 120
    assert context.report_id == "session:s1"
    projected = _materials(MaterialEvidenceParams(material_ids=["m1#2"], field_concepts=["sequence"]), context)
    assert projected["rows"][0]["data"]["rna_class"] == "dsRNA"
    assert projected["rows"][0]["source_locators"][0]["material_id"] == "m1"

    with pytest.raises(WorkbenchError) as changed:
        resolve_chat_sequences(Service(), "owner", "workspace",
                               [{**reference[0], "content_hash": "old"}], "session:s1")
    assert changed.value.code == "MATERIAL_CHANGED"


def test_selected_class_prevents_conflicting_database_scope():
    class Context:
        selected_rna_class = "siRNA"

    scope = ToolCallCompiler._sequence_class_scope([], Context())
    assert scope == [{"field_concept": "rna_type", "operator": "eq", "value": "siRNA"}]
    with pytest.raises(ValueError, match="sequence_class_conflicts"):
        ToolCallCompiler._sequence_class_scope(
            [{"field_concept": "rna_type", "operator": "eq", "value": "dsRNA"}], Context())


def test_chat_context_executes_material_then_sequence_tool_without_report():
    source = {"raw_text": "ACGU" * 6}
    material = {"id": "m1", "kind": "sequence", "title": "Candidate", "source": source,
                "content_hash": "v1", "normalized": normalize_sequence(source)}

    class Service:
        def get_workspace(self, owner, workspace_id):
            return {"revision": 1, "state": {"materials": [material]}}

    context = resolve_chat_sequences(Service(), "owner", "workspace",
        [{"material_id": "m1", "record_id": "1", "content_hash": "v1"}], "session:s1")
    catalog = EvidenceCatalog(table_columns={
        table: [str(column["key"]) for column in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }, strict_registry=False)
    task = Task.model_validate({"id": "t1", "question": "Analyze selected sequence", "goal": "Analyze",
        "requirements": {"answer_requirements": [{"kind": "record_set", "source_sets": ["selected_materials"]}]}})
    compiled = ToolCallCompiler(catalog).compile_intent(
        ToolIntent(id="i1", task_id="t1", tool="material_evidence_query",
                   argument_intent={"material_ids": ["m1#1"]}),
        tasks={"t1": task}, evidence=[], intent_evidence_ids={}, analysis_context=context)
    assert compiled.allowed
    executor = ToolExecutor(catalog)
    first = executor.execute_many(compiled.call, round_number=1, evidence_id="session:s1:e1",
                                  analysis_context=context, evidence_by_id={})[0]
    assert first.status == "ok"
    unit_id = first.facts["rows"][0]["evidence_unit_id"]
    second_call = ToolCall(id="i2", task_id="t1", tool="sequence_similarity_search", params={
        "query_evidence_id": first.id, "query_unit_id": unit_id,
        "candidate_refs": [{"evidence_id": first.id, "evidence_unit_id": unit_id}],
    })
    second = executor.execute_many(second_call, round_number=2, evidence_id="session:s1:e2",
                                   analysis_context=context, evidence_by_id={first.id: first})[0]
    assert second.status == "ok"
    assert second.facts["rows"][0]["data"]["identity"] == 100


def test_database_sequence_candidates_are_filtered_before_alignment():
    class Cursor:
        def __init__(self, rows):
            self.rows = list(rows)

        def fetchall(self):
            return self.rows

        def fetchmany(self, count):
            rows, self.rows = self.rows[:count], self.rows[count:]
            return rows

    class Connection:
        def __init__(self):
            self.statements = []

        def execute(self, sql, params=()):
            self.statements.append((sql, list(params)))
            if sql.startswith("PRAGMA"):
                return Cursor([{"name": name} for name in ("row_id", "ID", "RNA Sequence", "RNA Type")])
            return Cursor([{"row_id": 1, "seq_id": "seq-1", "sequence": "A" * 21}])

    conn = Connection()
    result = sequence_similarity_search("A" * 21, conn=conn, databases=["sigs"], rna_class="siRNA")
    sql, params = conn.statements[-1]
    assert '"RNA Type" = ?' in sql
    assert params[0] == "siRNA"
    assert result["scope"]["rna_class_filter"] == "siRNA"


def test_chat_route_passes_authorized_sequence_to_assistant(monkeypatch):
    source = {"raw_text": "A" * 21}
    material = {"id": "m1", "kind": "sequence", "title": "Candidate", "source": source,
                "content_hash": "v1", "normalized": normalize_sequence(source)}

    class Service:
        def get_workspace(self, owner, workspace_id):
            assert (owner, workspace_id) == ("owner", "workspace")
            return {"revision": 1, "state": {"materials": [material]}}

    seen = []

    def stream(messages, session_key, plan_only, **kwargs):
        seen.append(kwargs["sequence_context"])
        yield {"type": "result", "data": AnswerResponse(
            contract_version="2.0", request_id=kwargs["request_id"],
            content="ok", markdown="ok", metadata={})}

    monkeypatch.setattr(ai_routes, "get_workbench_service", lambda: Service())
    monkeypatch.setattr(ai_routes, "get_ai_response_stream", stream)
    monkeypatch.setattr(ai_routes, "_apply_rate_limit", lambda _: None)
    monkeypatch.setattr(ai_routes, "try_acquire_session_gate", lambda _: SimpleNamespace(release=lambda: None))
    app = Flask(__name__)
    app.register_blueprint(ai_routes.ai_bp, url_prefix="/api")
    body = {"messages": [{"role": "user", "content": "Analyze this sequence"}], "session_id": "s1",
            "sequence_context": {"workspace_id": "workspace", "records": [
                {"material_id": "m1", "record_id": "1", "content_hash": "v1"}]}}
    response = app.test_client().post("/api/ai/chat/stream", json=body,
                                      headers={"X-AI-Article-Search-Session": "owner"})
    assert response.status_code == 200
    payload = response.data
    assert seen and seen[0].selected_rna_class == "siRNA"
    assert b'"event":"complete"' in payload


def test_attached_sequence_uses_evidence_workflow_even_for_definition_question(monkeypatch):
    context = SimpleNamespace(report_id="session:s1")
    seen = []

    class Workflow:
        def run(self, question, **kwargs):
            seen.append((question, kwargs["sequence_context"], kwargs["session_state"].session_id))
            raise RuntimeError("sentinel")

    monkeypatch.setattr(ai_service, "_new_assistant_workflow", lambda: Workflow())
    monkeypatch.setattr(ai_service, "call_answer_llm", lambda *_: pytest.fail("model-only path used"))
    result = list(ai_service.run_ai_pipeline(
        [{"role": "user", "content": "What is this sequence?"}],
        session_key="session:s1", _assistant_locked_state=SessionState(session_id="session:s1"),
        sequence_context=context,
    ))
    assert seen == [("What is this sequence?", context, "session:s1")]
    assert result[-1]["data"].kind == "error"
