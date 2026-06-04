"""Suggest corrected user questions after recoverable assistant failures."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

from .ai_indexes.shared import get_shared_schema_index
from .answer_summarizer import _OBVIOUS_CLARIFICATION_RE
from .deepseek_http_client import post_chat_completions


BUSY_MESSAGE = "The model is busy. Please try again later."
EN_CORRECTION_MESSAGE = "Your question is not specific enough. Here are suggested corrected questions."
ZH_CORRECTION_MESSAGE = "\u4f60\u63d0\u51fa\u7684\u95ee\u9898\u4e0d\u591f\u7cbe\u786e\uff0c\u5df2\u4e3a\u60a8\u63d0\u51fa\u4ee5\u4e0b\u6821\u6b63\u540e\u95ee\u9898\u5019\u9009\u3002"
MAX_CORRECTION_CANDIDATES = 3


@dataclass
class ErrorRecoveryResult:
    candidates: list[str] = field(default_factory=list)
    language: str = "en"

    @property
    def message(self) -> str:
        return ZH_CORRECTION_MESSAGE if self.language == "zh" else EN_CORRECTION_MESSAGE


def correction_response(
    original_query: str,
    error_code: str,
    candidates: list[str],
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    language = _message_language(original_query)
    normalized = _normalize_candidates(candidates)
    return {
        "intent": "chat_qa",
        "mode": "query_correction",
        "content": ZH_CORRECTION_MESSAGE if language == "zh" else EN_CORRECTION_MESSAGE,
        "markdown": ZH_CORRECTION_MESSAGE if language == "zh" else EN_CORRECTION_MESSAGE,
        "correction_candidates": [
            {"label": candidate, "value": candidate}
            for candidate in normalized
        ],
        "error_code": error_code,
        "metadata": dict(metadata or {}),
        "sources": [],
    }


def busy_response(original_query: str | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    response = {
        "intent": "chat_qa",
        "mode": "error",
        "content": BUSY_MESSAGE,
        "markdown": BUSY_MESSAGE,
        "sources": [],
        "error_code": "model_busy",
        "metadata": dict(metadata or {}),
    }
    if original_query:
        response["retry_query"] = original_query
    return response


def build_database_context(
    *,
    hints: dict[str, Any] | None = None,
    plan: dict[str, Any] | None = None,
    max_tables: int = 5,
    max_fields_per_table: int = 18,
) -> dict[str, Any]:
    """Return schema-level context only; never include executed SQL rows."""
    hints = hints or {}
    schema_index = get_shared_schema_index()
    tables = list(hints.get("table_hints") or (plan or {}).get("tables") or schema_index.all_tables())[:max_tables]
    table_context = []
    for table in tables:
        fields = []
        for field in schema_index.fields_for_table(table)[:max_fields_per_table]:
            item = {
                "column": field.column,
                "data_type": field.data_type,
            }
            if field.enums:
                item["enums"] = list(field.enums[:8])
            fields.append(item)
        table_context.append({"table": table, "fields": fields})

    bound_slots = hints.get("bound_slots")
    return {
        "tables": table_context,
        "recognized_tables": list(hints.get("table_hints") or []),
        "recognized_schema_matches": _safe_schema_matches(hints.get("schema_matches") or []),
        "recognized_values": _safe_value_mappings(hints.get("value_mappings") or []),
        "bound_slots": bound_slots.to_metadata() if hasattr(bound_slots, "to_metadata") else {},
        "plan_summary": _safe_plan_summary(plan or {}),
    }


class ErrorRecoveryAdvisor:
    def __init__(self, llm_call=None):
        self._llm_call = llm_call or _call_llm

    def suggest_query_corrections(
        self,
        original_query: str,
        error_code: str,
        error_detail: str = "",
        database_context: dict[str, Any] | None = None,
    ) -> ErrorRecoveryResult:
        language = _message_language(original_query)
        payload = {
            "original_query": original_query,
            "error_code": error_code,
            "error_detail": str(error_detail or "")[:500],
            "database_context": database_context or {},
            "response_language": "Chinese" if language == "zh" else "English",
        }
        response = self._llm_call(
            [
                {
                    "role": "system",
                    "content": (
                        "You rewrite imprecise RNAi database assistant questions into 2 to 3 "
                        "specific, executable database questions.\n\n"
                        "EXECUTABILITY REQUIREMENT:\n"
                        "  Each question MUST be directly convertible to a complete SQL query "
                        "without asking the user for any additional information.\n"
                        "  - Include at least one concrete value from the original query or schema context "
                        "(a gene name, species name, efficiency level, RNA type, delivery method).\n"
                        "  - Do NOT ask the user to choose or specify (e.g., 'Which X are you interested in?', "
                        "'Do you want to see X?', 'Would you like to filter by X?').\n\n"
                        "Use only the supplied schema and parsing context. "
                        "Do not invent database facts or record values.\n"
                        "Use the requested response language for every candidate.\n"
                        'Return JSON only: {"candidates": ["question 1", "question 2"]}'
                    ),
                },
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)},
            ],
            temperature=0.2,
        )
        content = response["choices"][0]["message"]["content"].strip()
        candidates = _parse_candidates(content)
        candidates = _normalize_candidates(candidates)
        if not candidates:
            raise ValueError("Error recovery returned no candidates.")
        return ErrorRecoveryResult(candidates=candidates, language=language)


def _call_llm(messages, temperature=0.2):
    key = DEEPSEEK_API_KEY
    if not key:
        raise ValueError("API Key not configured.")
    response = post_chat_completions(
        DEEPSEEK_API_BASE,
        key,
        {"model": DEEPSEEK_MODEL, "messages": messages, "temperature": temperature, "response_format": {"type": "json_object"}},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def _message_language(text: str) -> str:
    raw = str(text or "")
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", raw))
    has_latin = bool(re.search(r"[A-Za-z]", raw))
    return "zh" if has_cjk and not has_latin else "en"


def _parse_candidates(content: str) -> list[str]:
    text = str(content or "").strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if match:
        text = match.group(1).strip()
    parsed = json.loads(text)
    if isinstance(parsed, dict):
        parsed = parsed.get("candidates") or parsed.get("correction_candidates") or []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []


def _normalize_candidates(candidates: list[str]) -> list[str]:
    result = []
    seen = set()
    for item in candidates or []:
        candidate = re.sub(r"\s+", " ", str(item or "")).strip()
        if not candidate:
            continue
        if _OBVIOUS_CLARIFICATION_RE.search(candidate):
            continue
        key = candidate.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
        if len(result) >= MAX_CORRECTION_CANDIDATES:
            break
    return result


def _safe_schema_matches(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    safe = []
    for item in items[:8]:
        if not isinstance(item, dict):
            continue
        safe.append({
            "table": item.get("table"),
            "column": item.get("column"),
            "score": item.get("score"),
        })
    return safe


def _safe_value_mappings(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    safe = []
    for item in items[:8]:
        if not isinstance(item, dict):
            continue
        safe.append({
            "column": item.get("column"),
            "value": item.get("value"),
            "matched_alias": item.get("matched_alias"),
        })
    return safe


def _safe_plan_summary(plan: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(plan, dict):
        return {}
    return {
        "tool": plan.get("tool"),
        "task_type": plan.get("task_type"),
        "tables": list(plan.get("tables") or []),
        "filters": list(plan.get("filters") or []),
        "select": list(plan.get("select") or []),
        "aggregations": list(plan.get("aggregations") or []),
        "group_by": list(plan.get("group_by") or []),
        "order_by": list(plan.get("order_by") or []),
    }
