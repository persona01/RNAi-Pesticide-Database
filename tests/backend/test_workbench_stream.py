"""Chat stream contracts.

Report generation is no longer a stream: it is queued through the workbench API
and runs in ``workers.report_worker`` (see ``test_workbench_job.py``). This file
keeps the chat, follow-up and transport contracts that remain on SSE.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from api import ai_routes
from services import ai_service
from services.contracts import AnswerResponse


@pytest.fixture
def harness(monkeypatch):
    service = SimpleNamespace(
        get_report=Mock(),
        get_workspace=Mock(),
        reader_entities=Mock(),
        prepare_run=Mock(side_effect=AssertionError("the chat stream must never start a report")),
    )
    monkeypatch.setattr(ai_routes, "get_workbench_service", lambda: service)
    monkeypatch.setattr(ai_routes, "_apply_rate_limit", lambda _: None)
    monkeypatch.setattr(
        ai_routes, "try_acquire_session_gate",
        Mock(return_value=SimpleNamespace(release=Mock())))
    monkeypatch.setattr(ai_routes, "SSE_HEARTBEAT_SECONDS", 0.01)
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(ai_routes.ai_bp, url_prefix="/api")
    body = {"workbench_context": {"workspace_id": "workspace", "report_id": "report"},
            "session_id": "untrusted-chat-session", "messages": [{"role": "user", "content": "ignore snapshot"}]}
    h = SimpleNamespace(service=service, body=body, client=app.test_client())
    h.post = lambda **kwargs: h.client.post(
        "/api/ai/chat/stream", json=kwargs.pop("body", h.body),
        headers=kwargs.pop("headers", {"X-AI-Article-Search-Session": "reader-owner"}),
        buffered=False, **kwargs)
    return h


def events(response):
    return [json.loads(block[6:]) for chunk in response.iter_encoded()
            for block in chunk.decode().split("\n\n") if block.startswith("data: ")]


def test_report_generation_points_at_the_run_endpoint(harness):
    response = harness.post()
    assert response.status_code == 400
    assert response.mimetype == "application/json"
    assert response.get_json()["code"] == "REPORT_USE_RUN_ENDPOINT"
    harness.service.prepare_run.assert_not_called()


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


def test_rate_limit_still_applies(harness, monkeypatch):
    monkeypatch.setattr(ai_routes, "_apply_rate_limit", lambda _: ({"error": "limited"}, 429))
    assert harness.post().status_code == 429
    harness.service.prepare_run.assert_not_called()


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
