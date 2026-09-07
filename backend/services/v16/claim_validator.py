from __future__ import annotations

import re
from dataclasses import dataclass

from .contracts import (
    AnswerPacket,
    ComposerOutput,
    EvidenceItem,
    FactAtom,
    JudgeOutput,
    role_supports_answer,
)
from .evidence_projection import numeric_atoms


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

    answer_numbers = _numbers(answer.answer)
    has_numeric_answer_evidence = bool(
        _packet_numeric_atoms(answer_packet)
        if answer_packet is not None
        else [
            atom
            for item in accepted
            if role_supports_answer(item.evidence_role)
            for atom in numeric_atoms(item)
        ]
    )
    if answer_numbers and has_numeric_answer_evidence and not answer.claims:
        hard_violations.append("numeric answer fact lacks a cited claim")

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
        cited_atoms = (
            _packet_numeric_atoms(answer_packet, set(claim.evidence_ids))
            if answer_packet is not None
            else [
                atom
                for evidence_id in claim.evidence_ids
                if evidence_id in accepted_by_id
                for atom in numeric_atoms(accepted_by_id[evidence_id])
            ]
        )
        for sentence in _sentences(claim.claim):
            reason = ""
            if unknown_ids:
                reason = "claim cited evidence outside accepted set"
            elif invalid_roles:
                reason = "claim cited non-answer evidence"
            else:
                numbers = _numbers(sentence)
                if numbers and not all(_supported(number, cited_atoms) for number in numbers):
                    reason = "numeric claim unsupported by cited evidence"
                elif _page_count_semantic_violation(sentence, numbers, cited_atoms):
                    reason = "page count claim uses total_count as displayed count"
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

    supported_claim_sentences = {
        sentence
        for detail in claim_details
        for sentence in detail.supported_sentences
    }
    unsupported_answer_sentences: list[str] = []
    answer_atoms = (
        _packet_numeric_atoms(answer_packet)
        if answer_packet is not None
        else [
            atom
            for item in accepted
            if role_supports_answer(item.evidence_role)
            for atom in numeric_atoms(item)
        ]
    )
    if answer_atoms:
        for sentence in _sentences(answer.answer):
            numbers = _numbers(sentence)
            if not numbers or sentence in supported_claim_sentences:
                continue
            if _is_cross_metric_ranking(sentence, accepted):
                continue
            if (
                not all(_supported(number, answer_atoms) for number in numbers)
                or _page_count_semantic_violation(sentence, numbers, answer_atoms)
            ):
                unsupported_answer_sentences.append(sentence)
                hard_violations.append("numeric answer sentence unsupported by cited evidence")

    if any(item.kind == "empty_evidence" for item in accepted):
        if any(_asserts_real_world_absence(sentence) for sentence in _sentences(answer.answer)):
            hard_violations.append("empty evidence used as real-world absence")

    metric_groups = {
        (str(atom.get("metric") or ""), str(atom.get("unit") or ""))
        for item in accepted
        if item.tool == "effect_numeric_extract"
        for atom in numeric_atoms(item)
        if atom.get("kind") == "effect"
    }
    ranking_terms = ("overall rank", "best overall", "total ranking")
    if len(metric_groups) > 1 and any(term in answer.answer.lower() for term in ranking_terms):
        soft_warnings.append("cross-metric effect ranking forbidden")

    hard = tuple(dict.fromkeys(hard_violations))
    soft = tuple(dict.fromkeys(soft_warnings))
    return ClaimValidationResult(
        valid=not hard,
        violations=tuple(dict.fromkeys((*hard, *soft))),
        hard_violations=hard,
        soft_warnings=soft,
        unsupported_claims=tuple(dict.fromkeys(unsupported)),
        claim_details=tuple(claim_details),
        unsupported_answer_sentences=tuple(dict.fromkeys(unsupported_answer_sentences)),
    )


def _packet_numeric_atoms(
    packet: AnswerPacket | None,
    evidence_ids: set[str] | None = None,
) -> list[dict]:
    if packet is None:
        return []
    allowed = evidence_ids
    result: list[dict] = []
    for atom in packet.facts:
        if allowed is not None and atom.evidence_id not in allowed:
            continue
        result.extend(_numeric_values_from_fact(atom))
    return result


def _numeric_values_from_fact(atom: FactAtom) -> list[dict]:
    kind = atom.kind
    if isinstance(atom.value, (int, float)) and not isinstance(atom.value, bool):
        return [{"kind": kind, "value": atom.value}]
    if not isinstance(atom.value, dict):
        return []
    key_kinds = {
        "total": "total_count",
        "total_count": "total_count",
        "returned_count": "returned_count",
        "row_count": "row_count",
        "total_returned": "row_count",
        "count": "count",
        "value": kind,
        "percentage": kind,
    }
    return [
        {"kind": key_kinds[key], "value": value}
        for key, value in atom.value.items()
        if key in key_kinds
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
    ]


def _supported(number: float, atoms: list[dict]) -> bool:
    for atom in atoms:
        expected = atom.get("value")
        if isinstance(expected, (int, float)):
            tolerance = max(0.05, abs(float(expected)) * 0.005)
            if abs(number - float(expected)) <= tolerance:
                return True
    return False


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


def _asserts_real_world_absence(sentence: str) -> bool:
    lowered = sentence.lower()
    return any(
        term in lowered
        for term in ("does not exist", "no such", "absent in reality")
    )


def _page_count_semantic_violation(
    sentence: str,
    numbers: list[float],
    atoms: list[dict],
) -> bool:
    lowered = sentence.lower()
    display_terms = ("displayed", "shown", "on this page", "current page", "returned")
    if not numbers or not any(term in lowered for term in display_terms):
        return False
    totals = {
        float(atom["value"])
        for atom in atoms
        if atom.get("kind") == "total_count" and isinstance(atom.get("value"), (int, float))
    }
    returned = {
        float(atom["value"])
        for atom in atoms
        if atom.get("kind") in {"returned_count", "row_count"}
        and isinstance(atom.get("value"), (int, float))
    }
    return any(number in totals and number not in returned for number in numbers)


def _is_cross_metric_ranking(sentence: str, accepted: list[EvidenceItem]) -> bool:
    lowered = sentence.lower()
    if not any(term in lowered for term in ("overall rank", "best overall", "total ranking")):
        return False
    metric_groups = {
        (str(atom.get("metric") or ""), str(atom.get("unit") or ""))
        for item in accepted
        if item.tool == "effect_numeric_extract"
        for atom in numeric_atoms(item)
        if atom.get("kind") == "effect"
    }
    return len(metric_groups) > 1
