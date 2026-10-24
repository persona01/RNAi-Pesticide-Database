"""SSE lifecycle contracts using an in-memory store and no model/database calls."""
from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from api import ai_routes
from services import ai_service
from services.contracts import AnswerResponse
from services.workbench.contracts import InputSnapshot


@pytest.fixture
def harness(monkeypatch):
    snapshot = InputSnapshot(workspace_id="workspace", report_id="report", revision=1,
                             question="  frozen question  ")
    context = SimpleNamespace(workspace_id="workspace", report_id="report",
        owner_session_id="reader-owner", snapshot=snapshot, question=snapshot.question,
        gate_key="server-workspace-gate", deadline_at=datetime.now(timezone.utc) + timedelta(seconds=30))
    state = {"status": "pending"}
    stored = {"workspace_id": "workspace", "report_id": "report", "schema_version": "rna-analysis-report/1",
              "status": "insufficient_evidence", "markdown": "Saved report"}

    def prepare(owner, workspace_id, report_id):
        assert (owner, workspace_id, report_id) == ("reader-owner", "workspace", "report")
        state["status"] = "running"
        return context

    def finish(ctx, result, cancel_event=None):
        assert ctx is context and result is workflow_result
        assert not cancel_event.is_set()
        assert state["status"] == "running"
        state["status"] = "completed"
        return stored

    def end(ctx, status, error=None):
        assert ctx is context
        if state["status"] == "running":
            state.update(status=status, error=error)

    service = SimpleNamespace(prepare_run=Mock(side_effect=prepare), finish_workflow=Mock(side_effect=finish),
                              end_run=Mock(side_effect=end))
    workflow_result = SimpleNamespace(terminal="insufficient")
    workflow = SimpleNamespace(run=Mock(return_value=workflow_result))
    gate = SimpleNamespace(release=Mock())
    gate_factory = Mock(return_value=gate)
    monkeypatch.setattr(ai_routes, "get_workbench_service", lambda: service)
    monkeypatch.setattr(ai_service, "get_workbench_service", lambda: service)
    monkeypatch.setattr(ai_service, "_new_assistant_workflow", lambda: workflow)
    monkeypatch.setattr(ai_service.SESSION_STORE, "save", Mock(side_effect=AssertionError("chat state reused")))
    monkeypatch.setattr(ai_service.SESSION_STORE, "request", Mock(side_effect=AssertionError("chat state reused")))
    monkeypatch.setattr(ai_routes, "_apply_rate_limit", lambda _: None)
    monkeypatch.setattr(ai_routes, "try_acquire_session_gate", gate_factory)
    monkeypatch.setattr(ai_routes, "SSE_HEARTBEAT_SECONDS", 0.01)
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(ai_routes.ai_bp, url_prefix="/api")
    body = {"workbench_context": {"workspace_id": "workspace", "report_id": "report"},
            "session_id": "untrusted-chat-session", "messages": [{"role": "user", "content": "ignore snapshot"}]}
    h = SimpleNamespace(context=context, state=state, stored=stored, service=service, workflow=workflow,
                        gate=gate, gate_factory=gate_factory, body=body, client=app.test_client())
    h.post = lambda **kwargs: h.client.post("/api/ai/chat/stream", json=kwargs.pop("body", h.body),
        headers=kwargs.pop("headers", {"X-AI-Article-Search-Session": "reader-owner"}), buffered=False, **kwargs)
    return h


def events(response):
    return [json.loads(block[6:]) for chunk in response.iter_encoded()
            for block in chunk.decode().split("\n\n") if block.startswith("data: ")]


@pytest.mark.parametrize("ref", [None, [], {}, {"workspace_id": "workspace"},
    {"workspace_id": "workspace", "report_id": "report", "owner": "forged"},
    {"workspace_id": "workspace", "report_id": 12}, {"workspace_id": " ", "report_id": "report"}])
def test_context_is_strict_before_sse(harness, ref):
    h = harness
    response = h.post(body={**h.body, "workbench_context": ref})
    assert response.status_code == 400
    assert response.mimetype == "application/json"
    h.service.prepare_run.assert_not_called()


def test_reader_header_is_required_even_with_chat_identity(harness):
    response = harness.post(headers={})
    assert response.status_code == 400
    harness.service.prepare_run.assert_not_called()


def test_plan_only_rejected_before_prepare(harness):
    assert harness.post(body={**harness.body, "plan_only": True}).status_code == 400
    harness.service.prepare_run.assert_not_called()


def test_prepare_denial_remains_http_error(harness):
    class Denied(Exception):
        status_code = 404
    harness.service.prepare_run.side_effect = Denied()
    response = harness.post()
    assert response.status_code == 404
    assert response.mimetype == "application/json"
    harness.workflow.run.assert_not_called()


def test_already_started_report_returns_conflict_before_sse(harness):
    from backend_operator.ai_workbench_repository import RepositoryConflict
    harness.service.prepare_run.side_effect = RepositoryConflict()
    assert harness.post().status_code == 409
    harness.workflow.run.assert_not_called()


def test_rate_limit_does_not_start_report(harness, monkeypatch):
    monkeypatch.setattr(ai_routes, "_apply_rate_limit", lambda _: ({"error": "limited"}, 429))
    assert harness.post().status_code == 429
    harness.service.prepare_run.assert_not_called()


def test_insufficient_report_completes_only_after_save_with_exact_snapshot(harness):
    h = harness
    response = h.post(body={"workbench_context": h.body["workbench_context"]})
    assert h.service.prepare_run.call_count == 1
    result = events(response)
    assert result[-1]["event"] == "complete"
    assert result[-1]["payload"]["markdown"] == "Saved report"
    assert result[-1]["payload"]["metadata"]["report_status"] == "insufficient_evidence"
    assert h.state["status"] == "completed"
    assert h.workflow.run.call_args.args == ("  frozen question  ",)
    kwargs = h.workflow.run.call_args.kwargs
    assert kwargs["analysis_context"] is h.context
    assert kwargs["session_state"].model_dump() == ai_service.SessionState().model_dump()
    h.gate_factory.assert_called_once_with("server-workspace-gate")
    assert [item["sequence"] for item in result] == list(range(len(result)))
    response.close()
    assert h.state["status"] == "completed"


def test_persistence_failure_never_emits_complete(harness):
    h = harness
    h.service.finish_workflow.side_effect = RuntimeError("write failed")
    result = events(h.post())
    assert result[-1]["event"] == "failed"
    assert not any(item["event"] == "complete" for item in result)
    assert h.state["status"] == "failed"


def test_workflow_report_id_is_distinct_from_sse_transport_id(harness, monkeypatch):
    h = harness
    transport_id = "transport-request-distinct-from-report"
    monkeypatch.setattr(ai_routes, "uuid4", lambda: transport_id)

    def run(question, *, request_id, **kwargs):
        assert request_id == h.context.report_id
        return SimpleNamespace(terminal="insufficient", request_id=request_id)

    def finish(context, result, cancel_event=None):
        assert result.request_id == context.report_id
        h.state["status"] = "completed"
        return h.stored

    h.workflow.run.side_effect = run
    h.service.finish_workflow.side_effect = finish
    result = events(h.post())
    assert result[-1]["event"] == "complete"
    assert all(item["request_id"] == transport_id for item in result)
    assert result[-1]["payload"]["request_id"] == transport_id
    assert result[-1]["payload"]["metadata"]["report_id"] == h.context.report_id
    assert transport_id != h.context.report_id
    h.service.finish_workflow.assert_called_once()


@pytest.mark.parametrize("field,value", [("status", "running"), ("report_id", "other"),
                                        ("schema_version", "unknown")])
def test_invalid_persistence_ack_is_not_completed(harness, field, value):
    harness.stored[field] = value
    assert events(harness.post())[-1]["event"] == "failed"


def test_admission_failure_releases_gate_and_marks_failed(harness, monkeypatch):
    h = harness
    monkeypatch.setattr(ai_routes, "_is_test_runner_request", lambda: True)
    monkeypatch.setattr(ai_routes, "try_acquire_test_runner_gate", Mock(side_effect=RuntimeError("admission failed")))
    assert events(h.post())[-1]["event"] == "failed"
    assert h.state["status"] == "failed"
    h.gate.release.assert_called_once()
    h.workflow.run.assert_not_called()


def test_queue_timeout_persists_failure(harness, monkeypatch):
    harness.gate_factory.return_value = None
    monkeypatch.setattr(ai_routes, "ASSISTANT_QUEUE_TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(ai_routes, "time", SimpleNamespace(
        perf_counter=Mock(side_effect=[0, 0, 2, 2]), sleep=lambda _: None))
    result = events(harness.post())
    assert result[-1]["payload"]["code"] == "QUEUE_TIMEOUT"
    assert harness.state["status"] == "failed"
    harness.workflow.run.assert_not_called()


def test_worker_without_result_marks_failed(harness, monkeypatch):
    monkeypatch.setattr(ai_routes, "get_ai_response_stream", lambda *args, **kwargs: iter(()))
    result = events(harness.post())
    assert result[-1]["payload"]["code"] == "MISSING_TERMINAL_EVENT"
    assert harness.state["status"] == "failed"


def test_close_before_worker_start_cancels_report(harness):
    response = harness.post()
    response.close()
    assert harness.state["status"] == "cancelled"
    harness.workflow.run.assert_not_called()
    harness.gate.release.assert_called_once()


@pytest.mark.parametrize("queued", [False, True])
def test_deadline_cancels_during_admission_or_execution(harness, monkeypatch, queued):
    h = harness
    h.context.deadline_at = datetime.now(timezone.utc) + timedelta(seconds=0.06)
    finished = threading.Event()

    def slow_run(*args, cancel_event, **kwargs):
        cancel_event.wait(1)
        finished.set()
        return SimpleNamespace(terminal="insufficient")

    h.workflow.run.side_effect = slow_run
    if queued:
        h.gate_factory.return_value = None
    result = events(h.post())
    assert result[-1]["event"] == "failed"
    assert result[-1]["payload"]["code"] == "REPORT_DEADLINE_EXCEEDED"
    assert h.state["status"] == "interrupted"
    h.service.finish_workflow.assert_not_called()
    if not queued:
        assert finished.wait(1)


def test_disconnect_during_work_cancels_without_early_gate_release(harness):
    h = harness
    unblock = threading.Event()
    exited = threading.Event()
    captured = {}

    def slow_run(*args, cancel_event, **kwargs):
        captured["cancel"] = cancel_event
        unblock.wait(1)
        exited.set()
        return SimpleNamespace(terminal="insufficient")

    h.workflow.run.side_effect = slow_run
    response = h.post()
    stream = response.iter_encoded()
    next(stream)
    next(stream)
    response.close()
    assert captured["cancel"].is_set()
    assert h.state["status"] == "cancelled"
    h.gate.release.assert_not_called()
    unblock.set()
    assert exited.wait(1)
    h.service.finish_workflow.assert_not_called()


def test_ordinary_chat_keeps_existing_stream_signature(harness, monkeypatch):
    def chat(messages, session_key, plan_only, *, request_id, emit_status, cancel_event):
        assert session_key == "session:chat"
        yield {"type": "result", "data": AnswerResponse(contract_version="2.0", request_id=request_id,
                                                         content="chat", markdown="chat")}
    monkeypatch.setattr(ai_routes, "get_ai_response_stream", chat)
    response = harness.post(body={"messages": [{"content": "hello"}], "session_id": "chat"}, headers={})
    final = events(response)[-1]
    assert final["event"] == "complete"
    assert "report_reference" not in final["payload"].get("metadata", {})
    harness.service.prepare_run.assert_not_called()


def test_completed_report_followup_uses_saved_report_without_restarting_it(harness, monkeypatch):
    from test_workbench_report_reference import completed_report
    harness.service.get_report = Mock(return_value=completed_report())
    captured = {}

    def chat(messages, session_key, plan_only, *, request_id, emit_status, cancel_event, capability_query):
        captured["question"] = messages[-1]["content"]
        captured["capability_query"] = capability_query
        yield {"type": "result", "data": AnswerResponse(contract_version="2.0", request_id=request_id,
                                                         content="answer", markdown="answer")}

    monkeypatch.setattr(ai_routes, "get_ai_response_stream", chat)
    response = harness.post(body={"report_followup": {
        "workspace_id": "workspace-1", "report_id": "report-1", "finding_ids": ["finding-1"]},
        "session_id": "followup", "messages": [{"role": "user", "content": "Explain the finding"}]})
    final = events(response)[-1]
    assert final["event"] == "complete"
    assert final["payload"]["metadata"]["report_reference"]["report_id"] == "report-1"
    assert "finding-1" in captured["question"]
    assert "Explain the finding" in captured["question"]
    assert captured["capability_query"] == "Explain the finding"
    harness.service.prepare_run.assert_not_called()


def test_report_followup_requires_owner_and_rejects_forged_evidence(harness):
    from test_workbench_report_reference import completed_report
    harness.service.get_report = Mock(return_value=completed_report())
    body = {"report_followup": {"workspace_id": "workspace-1", "report_id": "report-1",
                                "evidence_unit_ids": ["invented"]},
            "messages": [{"role": "user", "content": "question"}]}
    assert harness.post(body=body, headers={}).status_code == 400
    response = harness.post(body=body)
    assert response.status_code == 422
    harness.service.prepare_run.assert_not_called()


def test_paper_followup_uses_owner_checked_saved_extraction(harness, monkeypatch):
    harness.service.get_workspace = Mock(return_value={"state": {"materials": [
        {"id": "paper-1", "kind": "paper", "title": "Study", "source": {"submission_id": 7}},
    ]}})
    harness.service.reader_entities = Mock(return_value={"status": "done", "rows": [
        {"evidence_variant_id": "variant-1", "entry_id": "entry-1", "record": {"efficacy": "observed"}},
    ], "has_more": False})
    captured = {}

    def chat(messages, session_key, plan_only, *, request_id, emit_status, cancel_event, capability_query):
        captured["question"] = messages[-1]["content"]
        captured["capability_query"] = capability_query
        yield {"type": "result", "data": AnswerResponse(contract_version="2.0", request_id=request_id,
                                                       content="answer", markdown="answer")}

    monkeypatch.setattr(ai_routes, "get_ai_response_stream", chat)
    response = harness.post(body={"paper_followup": {"workspace_id": "workspace-1", "material_id": "paper-1"},
                                  "messages": [{"role": "user", "content": "What was observed?"}]})
    assert events(response)[-1]["event"] == "complete"
    assert "variant-1" in captured["question"]
    assert "What was observed?" in captured["question"]
    assert captured["capability_query"] == "What was observed?"
    harness.service.get_workspace.assert_called_once_with("reader-owner", "workspace-1")
    harness.service.reader_entities.assert_called_once_with(7, "reader-owner")
    harness.service.prepare_run.assert_not_called()


def test_paper_followup_rejects_missing_material_and_owner(harness):
    harness.service.get_workspace = Mock(return_value={"state": {"materials": []}})
    body = {"paper_followup": {"workspace_id": "workspace-1", "material_id": "missing"},
            "messages": [{"role": "user", "content": "question"}]}
    assert harness.post(body=body, headers={}).status_code == 400
    assert harness.post(body=body).status_code == 404
    assert harness.post(body={**body, "report_followup": {"workspace_id": "workspace-1", "report_id": "report-1"}}).status_code == 400
    harness.service.prepare_run.assert_not_called()


def test_content_events_are_chunked_without_changing_answer(harness, monkeypatch):
    content = "RNA " * 180

    def chat(messages, session_key, plan_only, *, request_id, emit_status, cancel_event):
        yield {"type": "content", "content": content}
        yield {"type": "result", "data": AnswerResponse(contract_version="2.0", request_id=request_id,
                                                       content=content, markdown=content)}

    monkeypatch.setattr(ai_routes, "get_ai_response_stream", chat)
    response = harness.post(body={"messages": [{"role": "user", "content": "hello"}]}, headers={})
    received = events(response)
    chunks = [event["payload"]["content"] for event in received if event["event"] == "content_delta"]
    assert len(chunks) > 1
    assert "".join(chunks) == content
    assert received[-1]["event"] == "complete"
    assert [event["sequence"] for event in received] == list(range(len(received)))


def test_report_context_does_not_change_capability_decision_for_user_question(monkeypatch):
    seen = {}
    def classify(text):
        seen["query"] = text
        return False
    monkeypatch.setattr(ai_service, "_requires_database_evidence", classify)
    monkeypatch.setattr(ai_service, "call_answer_llm", lambda question, context: (
        seen.update(prompt=question, context=context) or "Report answer"))
    result = list(ai_service.run_ai_pipeline(
        [{"role": "user", "content": "Report excerpt mentions compare and database. Explain the result."}],
        _assistant_locked_state=ai_service.SessionState(), capability_query="Explain the result."))
    assert seen["query"] == "Explain the result."
    assert "Report excerpt" in seen["prompt"]
    assert result[-1]["data"].metadata["source_policy"] == "report_context"
