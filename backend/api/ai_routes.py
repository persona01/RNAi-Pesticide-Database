"""Hybrid RAG pipeline endpoints."""

import os
from concurrent.futures import TimeoutError
from concurrent.futures.thread import ThreadPoolExecutor

from flask import Blueprint, jsonify, request

from auth.service import get_current_user, require_auth
from config import (
    AI_ALLOW_ANONYMOUS,
    AI_CHAT_MAX_REQUESTS_PER_DAY,
    AI_CHAT_MAX_REQUESTS_PER_WINDOW,
    AI_CHAT_RATE_LIMIT_WINDOW_SECONDS,
    AI_CHAT_TIMEOUT_SECONDS,
    AI_REQUIRE_AUTH,
    AI_SQL_ALLOW_DIRECT_EXECUTION,
    APP_ENV,
)
from services.request_limiter import RATE_LIMITER
from services.ai_service import get_ai_response

ai_bp = Blueprint("ai", __name__)
AI_SQL_ENABLED = os.getenv("AI_SQL_ENABLED", "false").strip().lower() == "true"
AI_SQL_MAX_ROWS = int(os.getenv("AI_SQL_MAX_ROWS", "200"))
AI_EXECUTOR = ThreadPoolExecutor(max_workers=4)


def _client_ip() -> str:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


def _request_actor():
    user = get_current_user()
    if user:
        return user, f"user:{user['id']}"
    return None, f"ip:{_client_ip()}"


def _enforce_ai_access():
    user, actor_key = _request_actor()
    if AI_REQUIRE_AUTH and user is None:
        return None, None, (jsonify({"error": "Authentication required"}), 401)
    if user is None and not AI_ALLOW_ANONYMOUS:
        return None, None, (jsonify({"error": "Anonymous AI access is disabled"}), 403)
    return user, actor_key, None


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
    _user, actor_key, access_error = _enforce_ai_access()
    if access_error:
        return access_error

    rate_limit_error = _apply_rate_limit(actor_key)
    if rate_limit_error:
        return rate_limit_error

    data = request.json or {}
    messages = data.get("messages", [])
    if not messages:
        return jsonify({"error": "No messages provided"}), 400

    try:
        future = AI_EXECUTOR.submit(get_ai_response, messages)
        result = future.result(timeout=AI_CHAT_TIMEOUT_SECONDS)
        if result.get("sql_result") and not AI_SQL_ENABLED:
            result["mode"] = "chat_only"
            result["sql_error"] = "SQL query mode is temporarily disabled."
            for key in ("sql_query", "sql_result", "data", "metadata"):
                result.pop(key, None)
        return jsonify(result)
    except TimeoutError:
        return jsonify({
            "error": "AI request timed out",
            "code": "ai_timeout",
            "message": "The model did not respond in time. Please retry later.",
        }), 504
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@ai_bp.route("/sql/execute", methods=["POST"])
def execute_sql():
    if not AI_SQL_ENABLED or APP_ENV == "production" or not AI_SQL_ALLOW_DIRECT_EXECUTION:
        return jsonify({"error": "SQL query mode is temporarily disabled."}), 503
    _, auth_error = require_auth()
    if auth_error:
        return auth_error

    query = ((request.json or {}).get("query", "") or "").strip()
    if not query:
        return jsonify({"error": "No SQL query provided"}), 400

    try:
        from services.plan_validator import PlanValidator
        from services.tool_executor import ToolExecutor

        valid, error = PlanValidator().validate_sql_string(query)
        if not valid:
            return jsonify({"error": error}), 400
        result = ToolExecutor().execute_raw_sql(query)
        if len(result.rows) > AI_SQL_MAX_ROWS:
            result.rows = result.rows[:AI_SQL_MAX_ROWS]
            result.warnings.append(f"Result truncated to {AI_SQL_MAX_ROWS} rows.")
        return jsonify({"columns": result.columns, "rows": result.rows, "warnings": result.warnings})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400
