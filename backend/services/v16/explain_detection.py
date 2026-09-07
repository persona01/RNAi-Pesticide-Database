from __future__ import annotations

import re
from typing import Any

from .contracts import (
    EvidenceItem,
    ExplainDetection,
    ExplainMark,
    ExplanationFrame,
    JudgeOutput,
)


EXPLAIN_CUE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("为什么", "why"),
    ("为何", "why"),
    ("怎么解释", "explain"),
    ("如何解释", "explain"),
    ("解释", "explain"),
    ("说明", "explain"),
    ("这说明什么", "meaning"),
    ("意味着什么", "meaning"),
    ("说明了什么", "meaning"),
    ("什么原因", "reason"),
    ("原因", "reason"),
    ("怎么会", "reason"),
    ("what does this mean", "meaning"),
    ("what does it mean", "meaning"),
    ("what does this indicate", "meaning"),
    ("what does it imply", "meaning"),
    ("why", "why"),
    ("explain", "explain"),
    ("how come", "why"),
    ("reason", "reason"),
    ("meaning", "meaning"),
    ("interpret", "explain"),
    ("cause", "reason"),
)

EXPLAIN_SENTENCE_SPLIT_RE = re.compile(r"[。！？?!；;\n]+")
EXPLAIN_CLAUSE_SPLIT_RE = re.compile(r"\b(?:and|or|then|also|plus|while|when|because|so|以及|并且|同时|还有|然后|再|并|而且)\b|，")


def detect_explain_request(question: str) -> ExplainDetection:
    text = str(question or "").strip()
    if not text:
        return ExplainDetection()
    clauses = _split_question(text)
    marks: list[ExplainMark] = []
    reason_codes: list[str] = []
    for index, clause in enumerate(clauses):
        lowered = clause.lower().strip()
        if not lowered:
            continue
        reason_code = _explain_reason_code(lowered)
        if not reason_code:
            continue
        marks.append(ExplainMark(
            id=f"m{index + 1}:{reason_code}",
            span=clause[:160],
            reason_code=reason_code,
            confidence="high" if reason_code in {"why", "explain", "meaning", "reason"} else "medium",
            clause_index=index,
        ))
        reason_codes.append(reason_code)
    unique_marks = _dedupe_marks(marks)
    return ExplainDetection(
        requested=bool(unique_marks),
        marks=tuple(unique_marks),
        reason_codes=tuple(dict.fromkeys(reason_codes)),
    )


def compress_explain_marks(detection: ExplainDetection) -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "id": mark.id,
            "span": mark.span,
            "reason_code": mark.reason_code,
            "confidence": mark.confidence,
            "clause_index": mark.clause_index,
        }
        for mark in detection.marks
    )


def derive_explanation_frame(
    accepted: list[EvidenceItem],
    judge: JudgeOutput,
    detection: ExplainDetection,
) -> ExplanationFrame | None:
    if not detection.requested:
        return None
    notes = []
    if judge.uncovered_question_parts:
        notes.append("judge retained uncovered question parts")
    if not accepted:
        notes.append("no accepted evidence available for explanation assembly")
    return ExplanationFrame(
        requested=True,
        marks=detection.marks,
        task_ids=tuple(dict.fromkeys(item.task_id for item in accepted)),
        uncovered_question_parts=judge.uncovered_question_parts,
        assembly_notes=tuple(notes),
    )


def _split_question(text: str) -> list[str]:
    chunks: list[str] = []
    for sentence in EXPLAIN_SENTENCE_SPLIT_RE.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        parts = [part.strip() for part in EXPLAIN_CLAUSE_SPLIT_RE.split(sentence) if part and part.strip()]
        chunks.extend(parts or [sentence])
    return chunks or [text]


def _explain_reason_code(lowered: str) -> str:
    for needle, reason_code in EXPLAIN_CUE_PATTERNS:
        if needle in lowered:
            return reason_code
    return ""


def _dedupe_marks(marks: list[ExplainMark]) -> list[ExplainMark]:
    seen: set[tuple[str, str, int]] = set()
    deduped: list[ExplainMark] = []
    for mark in marks:
        key = (mark.span, mark.reason_code, mark.clause_index)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(mark)
    return deduped
