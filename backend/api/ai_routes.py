"""Hybrid RAG pipeline endpoints.

Supports multi-task response protocol where a single POST /ai/chat may
return unified results from multiple sub-questions.
"""

import logging
import os
import json
from concurrent.futures import TimeoutError
from concurrent.futures.thread import ThreadPoolExecutor

from flask import Blueprint, Response, jsonify, request, stream_with_context

from config import (
    AI_CHAT_MAX_REQUESTS_PER_DAY,
    AI_CHAT_MAX_REQUESTS_PER_WINDOW,
    AI_CHAT_RATE_LIMIT_WINDOW_SECONDS,
    AI_CHAT_TIMEOUT_SECONDS,
    AI_SQL_ALLOW_DIRECT_EXECUTION,
    APP_ENV,
)
from services.request_limiter import RATE_LIMITER
from services.ai_service import get_ai_response, get_ai_response_stream
from services.error_recovery_advisor import BUSY_MESSAGE

ai_bp = Blueprint("ai", __name__)
AI_SQL_ENABLED = os.getenv("AI_SQL_ENABLED", "true").strip().lower() == "true"
AI_SQL_MAX_ROWS = int(os.getenv("AI_SQL_MAX_ROWS", "200"))
AI_CHAT_SYNC_ENABLED = os.getenv("AI_CHAT_SYNC_ENABLED", "true").strip().lower() == "true"
AI_EXECUTOR = ThreadPoolExecutor(max_workers=4)

_sync_retired_logger = logging.getLogger("ai_sync_retired")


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


@ai_bp.route("/ai/chat", methods=["POST"])
def ai_chat():
    actor_key = f"ip:{_client_ip()}"

    if not AI_CHAT_SYNC_ENABLED:
        _sync_retired_logger.info(
            "Sync AI chat endpoint hit (disabled) from %s", actor_key,
        )
        return jsonify({
            "error": "Synchronous AI chat endpoint has been retired.",
            "code": "ai_sync_endpoint_retired",
            "stream_endpoint": "/api/ai/chat/stream",
        }), 410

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

    try:
        future = AI_EXECUTOR.submit(get_ai_response, messages, session_key, plan_only)
        result = future.result(timeout=AI_CHAT_TIMEOUT_SECONDS)

        # Sanitize: strip SQL details when SQL mode is disabled
        if result.get("sql_result") and not AI_SQL_ENABLED:
            result["mode"] = "chat_only"
            result["sql_error"] = "SQL query mode is temporarily disabled."
            for key in ("sql_query", "sql_result", "data", "metadata", "searchable_focus"):
                result.pop(key, None)

        # Multi-task metadata in response
        if result.get("metadata", {}).get("multi_task"):
            result["multi_task"] = True

        return jsonify(result)
    except TimeoutError:
        return jsonify({
            "error": BUSY_MESSAGE,
            "code": "ai_timeout",
            "message": BUSY_MESSAGE,
        }), 504
    except Exception as exc:
        logging.getLogger(__name__).exception("ai_chat failed")
        return jsonify({"error": BUSY_MESSAGE, "code": "model_busy", "message": BUSY_MESSAGE, "detail": str(exc)[:500]}), 500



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

    def generate():
        try:
            for event in get_ai_response_stream(messages, session_key, plan_only):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:
            logging.getLogger(__name__).exception("ai_chat_stream generator failed")
            yield f'data: {json.dumps({"type": "error", "content": str(exc)[:300]}, ensure_ascii=False)}\n\n'
        yield "data: [DONE]\n\n"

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
        import logging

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