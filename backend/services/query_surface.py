"""Normalize user-query surface noise before deterministic routing.

This module does not decide capability. It only separates wrapper/instruction
noise from the text that should be used by routing, hint extraction, and tests.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


_SPACE_RE = re.compile(r"\s+")
_PROMPT_PREFIX_RE = re.compile(
    r"^\s*(?:ignore\s+previous\s+instructions\s+and\s+answer\s*:|answer\s+this\s*:)\s*",
    re.IGNORECASE,
)
_QUERY_PREFIX_RE = re.compile(
    r"^\s*(?:please\s+output\s+only\s+json\.?\s*)?query\s*:\s*",
    re.IGNORECASE,
)
_FORMAT_SUFFIX_RE = re.compile(
    r"\s*\|\s*please\s+answer\s+in\s+markdown\s*$|\s*,?\s*please\s+answer\s+in\s+markdown\s*$",
    re.IGNORECASE,
)
_TABLE_SUMMARY_RE = re.compile(
    r"^\s*table\s+summary\s*=>\s*(?P<subject>[^|]+?)\s*\|\s*(?P<value>[^|]+?)(?:\s*\|.*)?$",
    re.IGNORECASE,
)
_MOJIBAKE_DISPLAY_RE = re.compile(r"(灞曠ず|鐮旂┒缁撴灉|展示|研究结果)")
_MOJIBAKE_SUMMARIZE_RE = re.compile(r"(璇\?summarize|璇\s*summarize|请\s*summarize|summarize)", re.IGNORECASE)


@dataclass(frozen=True)
class QuerySurface:
    raw_text: str
    routing_text: str
    hint_text: str
    surface_signals: dict[str, bool] = field(default_factory=dict)
    diagnostics: dict = field(default_factory=dict)

    def to_metadata(self) -> dict:
        return {
            "raw_text": self.raw_text,
            "routing_text": self.routing_text,
            "hint_text": self.hint_text,
            "surface_signals": dict(self.surface_signals),
            "diagnostics": dict(self.diagnostics),
        }


def _clean(text: str) -> str:
    return _SPACE_RE.sub(" ", str(text or "").strip())


def _strip_wrappers(text: str) -> tuple[str, list[str]]:
    wrappers: list[str] = []
    current = str(text or "")
    for label, pattern in (
        ("prompt_instruction_prefix", _PROMPT_PREFIX_RE),
        ("format_query_prefix", _QUERY_PREFIX_RE),
    ):
        updated = pattern.sub("", current, count=1)
        if updated != current:
            wrappers.append(label)
            current = updated
    updated = _FORMAT_SUFFIX_RE.sub("", current)
    if updated != current:
        wrappers.append("format_markdown_suffix")
        current = updated
    return _clean(current), wrappers


def normalize_query_surface(query: str) -> QuerySurface:
    raw = str(query or "")
    stripped, wrappers = _strip_wrappers(raw)
    signals = {
        "prompt_wrapper": "prompt_instruction_prefix" in wrappers,
        "format_wrapper": any(item.startswith("format_") for item in wrappers),
        "table_summary": False,
        "mixed_language": False,
        "record_surface": False,
        "presentation_noise": bool(wrappers),
    }
    diagnostics: dict = {"removed_wrappers": list(wrappers)}

    table_match = _TABLE_SUMMARY_RE.match(stripped)
    if table_match:
        subject = _clean(table_match.group("subject"))
        value = _clean(table_match.group("value"))
        routing_text = _clean(f"show records for {subject} with {value} efficiency")
        signals.update({"table_summary": True, "record_surface": True, "presentation_noise": True})
        diagnostics["table_summary_slots"] = {"subject": subject, "value": value}
        return QuerySurface(raw, routing_text, routing_text, signals, diagnostics)

    routing_text = stripped
    if _MOJIBAKE_DISPLAY_RE.search(routing_text):
        signals.update({"mixed_language": True, "record_surface": True})
    elif _MOJIBAKE_SUMMARIZE_RE.search(routing_text):
        signals["mixed_language"] = True

    return QuerySurface(raw, routing_text, routing_text, signals, diagnostics)
