"""Hybrid RAG pipeline endpoints.

Exposes /ai/chat/stream (SSE) and /sql/execute.
The synchronous /ai/chat route has been retired.
"""

import logging
import os
from uuid import uuid4
from concurrent.futures import TimeoutError
from concurrent.futures.thread import ThreadPoolExecutor

from flask import Blueprint, Response, jsonify, request, stream_with_context
from pydantic import TypeAdapter

from config import (
    AI_CHAT_MAX_REQUESTS_PER_DAY,
    AI_CHAT_MAX_REQUESTS_PER_WINDOW,
    AI_CHAT_RATE_LIMIT_WINDOW_SECONDS,
    AI_SQL_ALLOW_DIRECT_EXECUTION,
    APP_ENV,
)
from services.request_limiter import RATE_LIMITER
from services.ai_service import get_ai_response_stream
from services.contracts.response import AssistantResponse
from services.contracts.sse import (
    CompleteEvent,
    ContentDeltaEvent,
    FailedEvent,
    FailurePayload,
    StatusEvent,
    StatusPayload,
    ToolStartedEvent,
    ToolStartedPayload,
    ContentDeltaPayload,
)

ai_bp = Blueprint("ai", __name__)
AI_SQL_ENABLED = os.getenv("AI_SQL_ENABLED", "true").strip().lower() == "true"
AI_SQL_MAX_ROWS = int(os.getenv("AI_SQL_MAX_ROWS", "200"))
AI_EXECUTOR = ThreadPoolExecutor(max_workers=4)
ASSISTANT_RESPONSE_ADAPTER = TypeAdapter(AssistantResponse)


def _client_ip() -> str:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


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


@ai_bp.route("/ai/chat/stream", methods=["POST"])
def ai_chat_stream():
    """SSE streaming endpoint for AI chat."""
    actor_key = f"ip:{_client_ip()}"
    rate_limit_error = _apply_rate_limit(actor_key)
    if rate_limit_error:
        return rate_limit_error

    data = request.json or {}
    messages = data.get("messages", [])
    if not messages:
        return jsonify({"error": "No messages provided"}), 400
    plan_only = bool(data.get("plan_only"))
    session_id = str(data.get("session_id") or "").strip()
    session_key = f"session:{session_id}" if session_id else actor_key
    request_id = str(uuid4())

    def generate():
        sequence = 0
        terminal_emitted = False

        def encode(event):
            return f"data: {event.model_dump_json()}\n\n"

        try:
            for internal in get_ai_response_stream(messages, session_key, plan_only, request_id=request_id):
                event_type = internal.get("type")
                if event_type == "status":
                    envelope = StatusEvent(
                        contract_version="2.0",
                        request_id=request_id,
                        sequence=sequence,
                        payload=StatusPayload(status=str(internal.get("status") or ""), detail=str(internal.get("detail") or "")),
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
                    envelope = ContentDeltaEvent(
                        contract_version="2.0",
                        request_id=request_id,
                        sequence=sequence,
                        payload=ContentDeltaPayload(content=str(internal.get("content") or "")),
                    )
                elif event_type == "result":
                    response = ASSISTANT_RESPONSE_ADAPTER.validate_python(internal.get("data"))
                    if response.kind == "error":
                        envelope = FailedEvent(
                            contract_version="2.0",
                            request_id=request_id,
                            sequence=sequence,
                            payload=FailurePayload(
                                code=response.code,
                                message=response.message,
                                retryable=response.retryable,
                            ),
                        )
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
        except Exception as exc:
            logging.getLogger(__name__).exception("ai_chat_stream generator failed")
            envelope = FailedEvent(
                contract_version="2.0",
                request_id=request_id,
                sequence=sequence,
                payload=FailurePayload(
                    code="STREAM_FAILURE",
                    message=str(exc)[:300],
                    retryable=False,
                ),
            )
            yield encode(envelope)
            return
        if not terminal_emitted:
            envelope = FailedEvent(
                contract_version="2.0",
                request_id=request_id,
                sequence=sequence,
                payload=FailurePayload(
                    code="MISSING_TERMINAL_EVENT",
                    message="Assistant stream ended without a terminal response.",
                    retryable=False,
                ),
            )
            yield encode(envelope)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@ai_bp.route("/sql/execute", methods=["POST"])
def execute_sql():
    if not AI_SQL_ENABLED or APP_ENV == "production" or not AI_SQL_ALLOW_DIRECT_EXECUTION:
        return jsonify({"error": "SQL query mode is temporarily disabled."}), 503

    query = ((request.json or {}).get("query", "") or "").strip()
    if not query:
        return jsonify({"error": "No SQL query provided"}), 400

    try:
        from services.plan_validator import PlanValidator
        from services.tool_executor import ToolExecutor

        validator = PlanValidator()
        valid, reason = validator.validate_sql_string(query)
        if not valid:
            return jsonify({"error": reason}), 422

        executor = ToolExecutor()
        future = AI_EXECUTOR.submit(executor.execute_raw_sql, query)
        result = future.result(timeout=30)
        return jsonify({
            "columns": result.columns,
            "rows": result.rows,
            "row_count": result.row_count,
            "warnings": result.warnings,
        })
    except TimeoutError:
        return jsonify({"error": "SQL query timed out after 30 seconds."}), 504
    except Exception as exc:
        logging.getLogger(__name__).exception("execute_sql failed")
        return jsonify({"error": "An internal error occurred."}), 500
