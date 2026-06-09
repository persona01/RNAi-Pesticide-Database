"""Pending clarification helpers for assistant conversations."""

from __future__ import annotations

import re


def is_continue_query(query: str) -> bool:
    normalized = re.sub(r"\s+", "", str(query or "").strip().lower())
    return normalized in {"缁х画", "continue", "goon", "proceed", "next"} or normalized.endswith("缁х画")


def match_clarification_choice(query: str, pending) -> dict | None:
    query_norm = re.sub(r"\s+", "", str(query or "").strip().lower())
    options = pending.get("options", []) if isinstance(pending, dict) else getattr(pending, "options", [])
    candidates = pending.get("candidates", []) if isinstance(pending, dict) else getattr(pending, "candidates", [])
    for candidate in [*options, *candidates]:
        terms = [candidate.get("label"), candidate.get("value"), *(candidate.get("aliases") or [])]
        for term in terms:
            term_norm = re.sub(r"\s+", "", str(term or "").strip().lower())
            if term_norm and term_norm in query_norm:
                return candidate
    return None


def pending_message(pending) -> str:
    candidates = pending.get("candidates", []) if isinstance(pending, dict) else pending.candidates
    options = [candidate.get("label") or candidate.get("value") for candidate in candidates[:3]]
    if options:
        return "鎴戣瘑鍒埌澶氫釜鍙兘鐨勭洰鏍囧铏紝璇烽€夋嫨涓€涓細" + " / ".join(options) + "銆?"
    return "璇疯ˉ鍏呬竴涓繀瑕佹潯浠讹紝浠ヤ究缁х画鏌ヨ銆?"


def capability_clarification_options() -> list[dict]:
    return [
        {
            "label": "Conceptual explanation",
            "value": "concept_answer",
            "aliases": ["concept", "conceptual", "explanation", "answer"],
        },
        {
            "label": "Database query",
            "value": "database_query",
            "aliases": ["database", "query", "sql", "data"],
        },
    ]
