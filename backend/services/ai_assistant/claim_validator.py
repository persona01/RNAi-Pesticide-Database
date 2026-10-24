from __future__ import annotations

import re
from dataclasses import dataclass

from .contracts import (
    AnswerPacket,
    ComposerOutput,
    EvidenceItem,
    JudgeOutput,
    role_supports_answer,
)


@dataclass(frozen=True)
class ClaimValidationDetail:
    claim_index: int
    evidence_ids: tuple[str, ...]
    supported_sentences: tuple[str, ...] = ()
    unsupported_sentences: tuple[str, ...] = ()
    violations: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClaimValidationResult:
    valid: bool
    violations: tuple[str, ...] = ()
    hard_violations: tuple[str, ...] = ()
    soft_warnings: tuple[str, ...] = ()
    unsupported_claims: tuple[str, ...] = ()
    claim_details: tuple[ClaimValidationDetail, ...] = ()
    unsupported_answer_sentences: tuple[str, ...] = ()


def validate_composed_answer(
    answer: ComposerOutput,
    accepted: list[EvidenceItem],
    judge: JudgeOutput,
    *,
    answer_packet: AnswerPacket | None = None,
) -> ClaimValidationResult:
    hard_violations: list[str] = []
    soft_warnings: list[str] = []
    unsupported: list[str] = []
    claim_details: list[ClaimValidationDetail] = []

    packet_answer_ids = {
        use.evidence_id
        for use in (answer_packet.uses if answer_packet else ())
        if use.role == "answer"
        and use.disposition == "accepted"
    }
    accepted_by_id = {
        item.id: item
        for item in accepted
        if answer_packet is None or item.id in packet_answer_ids
    }
    if not set(answer.used_evidence_ids).issubset(accepted_by_id):
        hard_violations.append("composer cited evidence outside accepted set")
    cited_roles = {
        accepted_by_id[evidence_id].evidence_role
        for evidence_id in answer.used_evidence_ids
        if evidence_id in accepted_by_id
    }
    if "binding_evidence" in cited_roles:
        hard_violations.append("composer cited binding evidence")
    if cited_roles - {"answer_evidence", "binding_evidence"}:
        hard_violations.append("composer cited non-answer evidence")

    if judge.uncovered_question_parts and not answer.limitations:
        soft_warnings.append("composer omitted uncovered limitations")

    for claim_index, claim in enumerate(answer.claims):
        claim_violations: list[str] = []
        supported_sentences: list[str] = []
        unsupported_sentences: list[str] = []
        unknown_ids = tuple(
            evidence_id for evidence_id in claim.evidence_ids
            if evidence_id not in accepted_by_id
        )
        invalid_roles = tuple(
            evidence_id for evidence_id in claim.evidence_ids
            if evidence_id in accepted_by_id
            and accepted_by_id[evidence_id].evidence_role != "answer_evidence"
        )
        reason = ""
        if unknown_ids:
            reason = "claim cited evidence outside accepted set"
        elif invalid_roles:
            reason = "claim cited non-answer evidence"
        for sentence in _sentences(claim.claim):
            if reason:
                unsupported_sentences.append(sentence)
                claim_violations.append(reason)
                hard_violations.append(reason)
            else:
                supported_sentences.append(sentence)
        if unsupported_sentences:
            unsupported.append(claim.claim)
        claim_details.append(ClaimValidationDetail(
            claim_index=claim_index,
            evidence_ids=tuple(claim.evidence_ids),
            supported_sentences=tuple(supported_sentences),
            unsupported_sentences=tuple(unsupported_sentences),
            violations=tuple(dict.fromkeys(claim_violations)),
        ))

    hard = tuple(dict.fromkeys(hard_violations))
    soft = tuple(dict.fromkeys(soft_warnings))
    return ClaimValidationResult(
        valid=not hard,
        violations=tuple(dict.fromkeys((*hard, *soft))),
        hard_violations=hard,
        soft_warnings=soft,
        unsupported_claims=tuple(dict.fromkeys(unsupported)),
        claim_details=tuple(claim_details),
        unsupported_answer_sentences=(),
    )


def _numbers(text: str) -> list[float]:
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", str(text))
    return [
        float(number)
        for number in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text)
    ]


def _sentences(text: str) -> list[str]:
    protected = re.sub(
        r"(?m)^(\s*\d+)\.(\s+)",
        r"\1<LIST_ORDINAL>\2",
        str(text),
    )
    return [
        sentence.replace("<LIST_ORDINAL>", ".").strip()
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", protected)
        if sentence.strip()
    ]
