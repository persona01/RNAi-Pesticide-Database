"""Hybrid RAG pipeline endpoints.

Exposes /ai/chat/stream (SSE). The synchronous /ai/chat route has been retired.
"""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from uuid import uuid4

from flask import Blueprint, Response, jsonify, request, stream_with_context
from pydantic import TypeAdapter

from config import (
    AI_CHAT_MAX_REQUESTS_PER_DAY,
    AI_CHAT_MAX_REQUESTS_PER_WINDOW,
    AI_CHAT_RATE_LIMIT_WINDOW_SECONDS,
    ASSISTANT_QUEUE_TIMEOUT_SECONDS,
)
from services.ai_service import get_ai_response_stream, get_workbench_service
from services.client_identity import client_ip
from services.assistant_runtime_guards import (
    AssistantCapacityError,
    TEST_RUNNER_HEADER,
    test_runner_enabled,
    try_acquire_session_gate,
    try_acquire_test_runner_gate,
)
from services.contracts.response import AssistantResponse
from services.contracts.sse import (
    CompleteEvent,
    ContentDeltaEvent,
    ContentDeltaPayload,
    FailedEvent,
    FailurePayload,
    StatusEvent,
    StatusPayload,
    ToolStartedEvent,
    ToolStartedPayload,
)
from services.request_limiter import RATE_LIMITER
from services.data_exposure_policy import safe_error_message

ai_bp = Blueprint("ai", __name__)
ASSISTANT_RESPONSE_ADAPTER = TypeAdapter(AssistantResponse)
SSE_HEARTBEAT_SECONDS = 5
SSE_QUEUE_SIZE = 32
# A client that stops reading must not hold a worker thread and its gates.
CLIENT_WRITE_MAX_WAIT_SECONDS = 30
# Live streams are the only requests that stay open for minutes. Bounding them
# per process keeps the gthread pool available for ordinary page requests.
SSE_MAX_INFLIGHT = max(1, int(os.getenv("SSE_MAX_INFLIGHT", "6")))
_SSE_SLOTS = threading.BoundedSemaphore(SSE_MAX_INFLIGHT)
_WORKER_DONE = object()


def _client_ip() -> str:
    return client_ip(request)


def _apply_rate_limit(actor_key: str):
    minute_ok, minute_retry = RATE_LIMITER.check(
        f"ai:window:{actor_key}",
        limit=AI_CHAT_MAX_REQUESTS_PER_WINDOW,
        window_seconds=AI_CHAT_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not minute_ok:
        return jsonify({
            "error": "AI request rate limit exceeded",
            "retry_after_seconds": minute_retry,
        }), 429

    day_ok, day_retry = RATE_LIMITER.check(
        f"ai:day:{actor_key}",
        limit=AI_CHAT_MAX_REQUESTS_PER_DAY,
        window_seconds=86400,
    )
    if not day_ok:
        return jsonify({
            "error": "AI daily quota exceeded",
            "retry_after_seconds": day_retry,
        }), 429

    return None


def _failed_event_from_response(request_id: str, sequence: int, response: AssistantResponse) -> FailedEvent:
    return FailedEvent(
        contract_version="2.0",
        request_id=request_id,
        sequence=sequence,
        payload=FailurePayload(
            code=response.code,
            message=response.message,
            retryable=response.retryable,
            details=dict(getattr(response, "metadata", None) or {}),
        ),
    )


def _failed_event(
    request_id: str,
    sequence: int,
    code: str,
    message: str,
    *,
    retryable: bool = False,
    details: dict | None = None,
) -> FailedEvent:
    return FailedEvent(
        contract_version="2.0",
        request_id=request_id,
        sequence=sequence,
        payload=FailurePayload(
            code=code,
            message=message,
            retryable=retryable,
            details=dict(details or {}),
        ),
    )


def _is_test_runner_request() -> bool:
    return bool(request.headers.get(TEST_RUNNER_HEADER)) and test_runner_enabled()


@ai_bp.route("/ai/chat/stream", methods=["POST"])
def ai_chat_stream():
    """SSE streaming endpoint for AI chat."""
    actor_key = f"ip:{_client_ip()}"
    is_test_runner = _is_test_runner_request()
    if not is_test_runner:
        rate_limit_error = _apply_rate_limit(actor_key)
        if rate_limit_error:
            return rate_limit_error

    data = request.json or {}
    if not isinstance(data, dict):
        return jsonify({"error": "Request must be an object"}), 400
    messages = data.get("messages", [])
    workbench_ref = data.get("workbench_context")
    report_followup = data.get("report_followup")
    paper_followup = data.get("paper_followup")
    if report_followup is not None and "workbench_context" in data:
        return jsonify({"error": "Choose report generation or report follow-up"}), 400
    if paper_followup is not None and (report_followup is not None or workbench_ref is not None):
        return jsonify({"error": "Choose one question context"}), 400
    if paper_followup is not None:
        if (not isinstance(paper_followup, dict)
                or set(paper_followup) != {"workspace_id", "material_id"}
                or any(not isinstance(value, str) or not value.strip() or len(value) > 200
                       for value in paper_followup.values())):
            return jsonify({"error": "Invalid paper follow-up reference"}), 400
        owner = str(request.headers.get("X-AI-Article-Search-Session") or "").strip()
        if not owner or len(owner) > 200:
            return jsonify({"error": "Reader session header is required"}), 400
        from services.workbench.materials import WorkbenchError
        from services.workbench.paper_reference import paper_followup_question, resolve_paper_reference
        try:
            paper_reference = resolve_paper_reference(
                get_workbench_service(), owner, paper_followup["workspace_id"], paper_followup["material_id"])
            enriched_question = paper_followup_question(messages, paper_reference)
        except WorkbenchError as exc:
            return jsonify({"error": str(exc), "code": exc.code}), exc.status_code
        except Exception:
            logging.getLogger(__name__).exception("Could not resolve paper follow-up")
            return jsonify({"error": "Paper follow-up unavailable"}), 503
        messages = [{"role": "user", "content": enriched_question}]
        capability_query = str(data["messages"][-1]["content"]).strip()
    if report_followup is not None:
        if (not isinstance(report_followup, dict)
                or set(report_followup) - {"workspace_id", "report_id", "finding_ids", "evidence_unit_ids"}
                or not all(isinstance(report_followup.get(key), str) and report_followup[key].strip()
                           for key in ("workspace_id", "report_id"))):
            return jsonify({"error": "Invalid report follow-up reference"}), 400
        owner = str(request.headers.get("X-AI-Article-Search-Session") or "").strip()
        if not owner or len(owner) > 200:
            return jsonify({"error": "Reader session header is required"}), 400
        from services.workbench.materials import WorkbenchError
        from services.workbench.report_reference import followup_question, resolve_report_reference
        try:
            reference = resolve_report_reference(
                get_workbench_service(), owner, report_followup["workspace_id"], report_followup["report_id"],
                finding_ids=report_followup.get("finding_ids", ()),
                evidence_unit_ids=report_followup.get("evidence_unit_ids", ()))
            enriched_question = followup_question(messages, reference)
        except WorkbenchError as exc:
            return jsonify({"error": str(exc), "code": exc.code}), exc.status_code
        except Exception:
            logging.getLogger(__name__).exception("Could not resolve report follow-up")
            return jsonify({"error": "Report follow-up unavailable"}), 503
        messages = [{"role": "user", "content": enriched_question}]
        capability_query = str(data["messages"][-1]["content"]).strip()
    if "workbench_context" in data and (
        not isinstance(workbench_ref, dict)
        or set(workbench_ref) != {"workspace_id", "report_id"}
        or any(not isinstance(v, str) or not v.strip() for v in workbench_ref.values())
    ):
        return jsonify({"error": "workbench_context requires only workspace_id and report_id"}), 400
    if workbench_ref is not None:
        owner = str(request.headers.get("X-AI-Article-Search-Session") or "").strip()
        if not owner or len(owner) > 200:
            return jsonify({"error": "Reader session header is required"}), 400
        # Reports are a background job now: the request must not stay open for
        # the length of a model run. Queue it, then poll GET .../reports/<id>.
        return jsonify({
            "error": "Reports run as a background job. "
                     "POST /api/ai/workspaces/<workspace_id>/reports/<report_id>/run, "
                     "then poll GET /api/ai/workspaces/<workspace_id>/reports/<report_id>.",
            "code": "REPORT_USE_RUN_ENDPOINT",
        }), 400
    if not messages:
        return jsonify({"error": "No messages provided"}), 400
    plan_only = bool(data.get("plan_only"))
    session_id = str(data.get("session_id") or "").strip()
    session_key = f"session:{session_id}" if session_id else f"anonymous:{uuid4()}"
    request_id = str(uuid4())
    cancel_event = threading.Event()

    def close_report():
        cancel_event.set()

    def generate():
        sequence = 0
        terminal_emitted = False
        session_gate = None
        test_gate = None
        queued_emitted = False
        worker_started = False
        worker_thread = None
        event_queue: queue.Queue = queue.Queue(maxsize=SSE_QUEUE_SIZE)
        stream_started = time.perf_counter()
        last_stage = "running"

        def encode(event) -> str:
            return f"data: {event.model_dump_json()}\n\n"

        def emit_status(status: str, detail: str) -> str:
            nonlocal sequence
            envelope = StatusEvent(
                contract_version="2.0",
                request_id=request_id,
                sequence=sequence,
                payload=StatusPayload(status=status, detail=detail),
            )
            sequence += 1
            return encode(envelope)

        def emit_failed(code: str, message: str, *, retryable: bool = False, details: dict | None = None) -> str:
            nonlocal sequence
            envelope = _failed_event(
                request_id=request_id,
                sequence=sequence,
                code=code,
                message=message,
                retryable=retryable,
                details=details,
            )
            sequence += 1
            return encode(envelope)

        def put_worker_event(item) -> bool:
            """Never spin for a client that stopped reading.

            A closed tab, a suspended laptop or a proxy that never reports the
            disconnect leaves nobody draining the queue. Give the stream a
            bounded wait, then cancel so the worker exits at its next check
            instead of holding gates until the report deadline.
            """
            give_up_at = time.monotonic() + CLIENT_WRITE_MAX_WAIT_SECONDS
            while not cancel_event.is_set():
                try:
                    event_queue.put(item, timeout=0.5)
                    return True
                except queue.Full:
                    if time.monotonic() >= give_up_at:
                        cancel_event.set()
                        return False
            return False

        def put_worker_status(status: str, detail: str = "") -> bool:
            return put_worker_event({"type": "status", "status": status, "detail": detail})

        def run_worker():
            try:
                for internal in get_ai_response_stream(
                    messages,
                    session_key,
                    plan_only,
                    request_id=request_id,
                    emit_status=put_worker_status,
                    cancel_event=cancel_event,
                    **({"capability_query": capability_query} if report_followup is not None or paper_followup is not None else {}),
                ):
                    if cancel_event.is_set():
                        break
                    if (report_followup is not None and internal.get("type") == "result"
                            and hasattr(internal.get("data"), "model_copy")):
                        response = internal["data"]
                        internal = {**internal, "data": response.model_copy(update={"metadata": {
                            **response.metadata,
                            "report_reference": {
                                "workspace_id": report_followup["workspace_id"],
                                "report_id": reference["report_id"],
                                "finding_ids": [item["id"] for item in reference["findings"]],
                                "evidence_unit_ids": [item["evidence_unit_id"] for item in reference["evidence"]],
                                "context_role": reference["context_role"],
                                "truncated": reference["truncated"],
                            },
                        }})}
                    if not put_worker_event(internal):
                        break
                    if internal.get("type") == "result":
                        break
            except AssistantCapacityError as exc:
                put_worker_event({
                    "type": "worker_exception",
                    "code": exc.code,
                    "message": exc.message,
                    "retryable": exc.retryable,
                    "details": {
                        "failure_category": "capacity_failure" if exc.code.startswith("QUEUE_") else "llm_failure",
                        **dict(exc.metadata),
                    },
                })
            except Exception as exc:
                logging.getLogger(__name__).exception("ai_chat_stream worker failed")
                put_worker_event({
                    "type": "worker_exception",
                    "code": "STREAM_FAILURE",
                    "message": safe_error_message(exc, "Assistant stream worker failed."),
                    "retryable": False,
                    "details": {
                        "failure_category": "stream_failure",
                        "failure_reason": "worker_exception",
                        "last_stage": last_stage,
                    },
                })
            finally:
                if test_gate:
                    test_gate.release()
                if session_gate:
                    session_gate.release()
                while not cancel_event.is_set():
                    try:
                        event_queue.put(_WORKER_DONE, timeout=1)
                        break
                    except queue.Full:
                        continue

        def wait_for_admission():
            nonlocal queued_emitted, session_gate, test_gate
            started = time.perf_counter()
            deadline = started + max(1, int(ASSISTANT_QUEUE_TIMEOUT_SECONDS))
            while True:
                if cancel_event.is_set():
                    raise AssistantCapacityError("STREAM_CANCELLED", "The client disconnected or cancelled the request.")
                if session_gate is None:
                    session_gate = try_acquire_session_gate(session_key)
                if is_test_runner and test_gate is None:
                    test_gate = try_acquire_test_runner_gate()
                if session_gate and (not is_test_runner or test_gate):
                    return
                if not queued_emitted:
                    detail = "Waiting for assistant capacity."
                    if is_test_runner and not test_gate:
                        detail = "Waiting for test-runner capacity."
                    yield emit_status("queued", detail)
                    queued_emitted = True
                if time.perf_counter() >= deadline:
                    waited_ms = round((time.perf_counter() - started) * 1000, 2)
                    raise AssistantCapacityError(
                        "QUEUE_TIMEOUT",
                        "Assistant request queue timed out.",
                        metadata={
                            "failure_category": "capacity_failure",
                            "resource": "session",
                            "session_key": session_key,
                            "mode": "test_runner" if is_test_runner else "user",
                            "capacity_wait_ms": waited_ms,
                        },
                    )
                time.sleep(0.05)

        try:
            yield from wait_for_admission()
            if queued_emitted:
                yield emit_status("admitted", "Assistant capacity granted.")
            yield emit_status("running", "Processing request.")
            worker_thread = threading.Thread(target=run_worker, name=f"ai-chat-stream-{request_id}", daemon=True)
            worker_thread.start()
            worker_started = True

            while True:
                if cancel_event.is_set():
                    yield emit_failed("STREAM_CANCELLED", "The client disconnected or cancelled the request.")
                    terminal_emitted = True
                    return
                try:
                    internal = event_queue.get(timeout=SSE_HEARTBEAT_SECONDS)
                except queue.Empty:
                    elapsed_seconds = int(time.perf_counter() - stream_started)
                    yield emit_status(
                        "still_running",
                        f"last_stage={last_stage}; elapsed_seconds={elapsed_seconds}",
                    )
                    continue

                if internal is _WORKER_DONE:
                    break

                event_type = internal.get("type")
                if event_type == "worker_exception":
                    yield emit_failed(
                        str(internal.get("code") or "STREAM_FAILURE"),
                        str(internal.get("message") or "Assistant stream worker failed."),
                        retryable=bool(internal.get("retryable")),
                        details=dict(internal.get("details") or {}),
                    )
                    terminal_emitted = True
                    return
                if event_type == "status":
                    last_stage = str(internal.get("status") or last_stage)
                    envelope = StatusEvent(
                        contract_version="2.0",
                        request_id=request_id,
                        sequence=sequence,
                        payload=StatusPayload(
                            status=str(internal.get("status") or ""),
                            detail=str(internal.get("detail") or ""),
                        ),
                    )
                elif event_type == "tool":
                    envelope = ToolStartedEvent(
                        contract_version="2.0",
                        request_id=request_id,
                        sequence=sequence,
                        payload=ToolStartedPayload(
                            tool=str(internal.get("tool") or ""),
                            subplan_id=internal.get("subplan_id"),
                            summary=str(internal.get("summary") or ""),
                        ),
                    )
                elif event_type == "content":
                    content = str(internal.get("content") or "")
                    for offset in range(0, len(content), 256):
                        yield encode(ContentDeltaEvent(
                            contract_version="2.0", request_id=request_id, sequence=sequence,
                            payload=ContentDeltaPayload(content=content[offset:offset + 256]),
                        ))
                        sequence += 1
                    continue
                elif event_type == "result":
                    response = ASSISTANT_RESPONSE_ADAPTER.validate_python(internal.get("data"))
                    if response.kind == "error":
                        envelope = _failed_event_from_response(request_id, sequence, response)
                    else:
                        envelope = CompleteEvent(
                            contract_version="2.0",
                            request_id=request_id,
                            sequence=sequence,
                            payload=response,
                        )
                    terminal_emitted = True
                elif event_type == "error":
                    continue
                else:
                    continue
                yield encode(envelope)
                sequence += 1
                if terminal_emitted:
                    return
        except AssistantCapacityError as exc:
            yield emit_failed(
                exc.code,
                exc.message,
                retryable=exc.retryable,
                details={"failure_category": "capacity_failure", **dict(exc.metadata)},
            )
            return
        except Exception as exc:
            logging.getLogger(__name__).exception("ai_chat_stream generator failed")
            yield emit_failed(
                "STREAM_FAILURE",
                safe_error_message(exc, "Assistant stream failed."),
                retryable=False,
                details={"failure_category": "stream_failure", "failure_reason": "stream_exception", "last_stage": "stream_encode"},
            )
            return
        finally:
            close_report()
            _release_slot()
            if not worker_started and test_gate:
                test_gate.release()
            if not worker_started and session_gate:
                session_gate.release()

        if not terminal_emitted:
            yield emit_failed(
                "MISSING_TERMINAL_EVENT",
                "Assistant stream ended without a terminal response.",
                retryable=False,
                details={"failure_category": "stream_failure", "failure_reason": "missing_terminal_event", "last_stage": "stream_end"},
            )

    if not _SSE_SLOTS.acquire(blocking=False):
        return jsonify({
            "error": "Too many live assistant streams. Retry shortly.",
            "code": "SSE_BUSY",
            "retry_after_seconds": 5,
        }), 503, {"Retry-After": "5"}

    released = False

    def _release_slot():
        nonlocal released
        if not released:
            released = True
            _SSE_SLOTS.release()

    response = Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
    response.call_on_close(_release_slot)
    response.call_on_close(close_report)
    return response
