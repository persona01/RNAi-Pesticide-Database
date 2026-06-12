from __future__ import annotations

import re
from typing import Literal

from .contracts import V16Model


class V16RouteDecision(V16Model):
    route: Literal["answer", "evidence", "clarification_candidate"]
    answer_parts: tuple[str, ...] = ()
    evidence_parts: tuple[str, ...] = ()
    reason: str = ""
    confidence: Literal["low", "medium", "high"] = "medium"


EVIDENCE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(database|records?|rows?|table|field|evidence)\b",
        r"\b(count|how many|number of|rank|top|most common|distribution|breakdown|compare|list|find|search)\b",
        r"\btarget genes?\b",
        r"数据库|记录|证据|查询|查找|统计|多少|几条|排名|最常见|分布|比较|列出|有哪些|靶基因",
    )
)
ANSWER_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(what is|define|explain|difference between|mechanism|why|how does|concept)\b",
        r"什么是|解释|区别|机制|原理|为什么|概念",
    )
)
MIXED_CONNECTORS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(and|also|then|plus)\b",
        r"并且|同时|另外|以及|，|,|；|;",
    )
)


class V16Router:
    """High-confidence route guard only; Planner resolves uncertain or mixed requests."""

    def __init__(self, *_args, **_kwargs):
        pass

    def route(self, question: str) -> V16RouteDecision:
        text = str(question or "").strip()
        if not text:
            return V16RouteDecision(
                route="clarification_candidate",
                reason="empty_question",
                confidence="high",
            )

        has_evidence = has_any(EVIDENCE_PATTERNS, text)
        has_answer = has_any(ANSWER_PATTERNS, text)
        has_connector = has_any(MIXED_CONNECTORS, text)

        if has_evidence and not has_answer and not looks_mixed(text, has_connector):
            return V16RouteDecision(
                route="evidence",
                evidence_parts=(text,),
                reason="high_confidence_database_evidence_action",
                confidence="high",
            )
        if has_answer and not has_evidence:
            return V16RouteDecision(
                route="answer",
                answer_parts=(text,),
                reason="high_confidence_concept_answer",
                confidence="high",
            )
        return V16RouteDecision(
            route="clarification_candidate",
            answer_parts=(),
            evidence_parts=(text,) if has_evidence else (),
            reason="route_uncertain_or_potentially_mixed",
            confidence="low",
        )


def has_any(patterns: tuple[re.Pattern[str], ...], text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


def looks_mixed(text: str, has_connector: bool) -> bool:
    if not has_connector:
        return False
    # A connector inside one plain evidence phrase should not force uncertainty.
    if re.search(r"\b(count|rank|top|distribution|compare)\b", text, re.IGNORECASE):
        return False
    return True


def split_question_parts(question: str) -> tuple[str, ...]:
    raw_parts = re.split(
        r"(?<=[?？])\s*|\s+(?:and|also|then|plus)\s+|(?:并且|同时|另外|以及)",
        question,
        flags=re.IGNORECASE,
    )
    parts = tuple(part.strip(" ,，?") for part in raw_parts if part.strip(" ,，?"))
    return parts or (question.strip(),)
