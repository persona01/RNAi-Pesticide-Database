"""Product-help detection and answer generation for the assistant."""

from __future__ import annotations

import json
import os
from pathlib import Path

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

from .ai_indexes._common import normalize_text
from .assistant_runtime_guards import llm_gate
from .deepseek_http_client import post_chat_completions


HELP_DOC_PATH = Path(__file__).resolve().parents[2] / "public" / "RAGdictionary" / "text-to-structure.md"
LLM_REQUEST_TIMEOUT_SECONDS = 30

PRODUCT_HELP_TERMS = (
    "\u5982\u4f55\u68c0\u7d22\u6570\u636e",
    "\u5982\u4f55\u4e0b\u8f7d\u6570\u636e",
    "\u68c0\u7d22\u6570\u636e",
    "\u4e0b\u8f7d\u6570\u636e",
    "\u4e0b\u8f7d",
    "\u5bfc\u51fa",
    "\u641c\u7d22",
    "\u6d4f\u89c8",
    "\u5e2e\u52a9",
    "\u4f7f\u7528\u8bf4\u660e",
    "how to search",
    "how to download",
    "search data",
    "download data",
    "export",
    "browse",
    "help",
    "usage",
    "\u600e\u4e48\u4e0b\u8f7d",
    "\u4e0b\u8f7d\u65b9\u5f0f",
    "\u5bfc\u51fa\u65b9\u5f0f",
    "\u5bfc\u51fa\u7ed3\u679c",
    "csv",
    "xlsx",
    "\u683c\u5f0f",
    "\u5168\u90e8",
    "\u6ca1\u6709\u7ed3\u679c",
    "\u7b5b\u9009\u540e\u6ca1\u6709\u7ed3\u679c",
    "\u7ed3\u679c\u5f88\u591a",
    "\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
    "\u54ea\u4e9b\u95ee\u9898\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
)

_help_reference_cache: str | None = None


def compact_text(text: str | None) -> str:
    return normalize_text(text).replace(" ", "")


def _has_navigation_language(query: str) -> bool:
    lowered = str(query or "").lower()
    q = compact_text(query)
    return any(token in lowered for token in ("open", "go to", "jump to", "navigate", "take me to")) or any(
        token in q for token in ("\u6253\u5f00", "\u8df3\u8f6c", "\u9875\u9762")
    )


def load_help_reference() -> str:
    global _help_reference_cache
    if _help_reference_cache is not None:
        return _help_reference_cache
    if not HELP_DOC_PATH.exists():
        _help_reference_cache = ""
        return ""
    try:
        _help_reference_cache = HELP_DOC_PATH.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        _help_reference_cache = ""
    return _help_reference_cache


def is_product_help_query(query: str) -> bool:
    query_norm = compact_text(query)
    if not query_norm:
        return False
    if _has_navigation_language(query):
        return False
    return any(compact_text(term) in query_norm for term in PRODUCT_HELP_TERMS)


def api_config() -> tuple[str, str, str]:
    return (
        DEEPSEEK_API_KEY or os.environ.get("OPENAI_API_KEY"),
        DEEPSEEK_API_BASE,
        DEEPSEEK_MODEL,
    )


def call_answer_llm(query: str, context: dict) -> str:
    key, base, model = api_config()
    if not key:
        raise ValueError("API Key not configured.")
    with llm_gate("answer", timeout_seconds=LLM_REQUEST_TIMEOUT_SECONDS):
        response = post_chat_completions(
            base_url=base,
            api_key=key,
            payload={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You answer conceptual questions about the RNAi pesticide database. "
                            "Use the provided context and general domain knowledge. "
                            "Return a concise Markdown answer. Do not mention internal planning or SQL."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Question: {query}\n\nContext: {json.dumps(context, ensure_ascii=False)}",
                    },
                ],
                "temperature": 0.2,
            },
            timeout=LLM_REQUEST_TIMEOUT_SECONDS,
        )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()
