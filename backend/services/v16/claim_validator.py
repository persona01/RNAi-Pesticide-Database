from __future__ import annotations

import re
from dataclasses import dataclass

from .contracts import ComposerOutput, EvidenceItem, JudgeOutput
from .evidence_projection import numeric_atoms


@dataclass(frozen=True)
class ClaimValidationResult:
    valid: bool
    violations: tuple[str, ...] = ()
    unsupported_claims: tuple[str, ...] = ()


def validate_composed_answer(
    answer: ComposerOutput,
    accepted: list[EvidenceItem],
    judge: JudgeOutput,
) -> ClaimValidationResult:
    violations = []
    unsupported = []
    if any(item.evidence_role != "answer_evidence" for item in accepted):
        violations.append("composer cited binding evidence")
    accepted_by_id = {item.id: item for item in accepted}
    if not set(answer.used_evidence_ids).issubset(accepted_by_id):
        violations.append("composer cited evidence outside accepted set")
    if judge.uncovered_question_parts and not answer.limitations:
        violations.append("composer omitted uncovered limitations")
    for claim in answer.claims:
        numbers = [float(number) for number in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", claim.claim)]
        cited_atoms = [
            atom
            for evidence_id in claim.evidence_ids
            if evidence_id in accepted_by_id
            for atom in numeric_atoms(accepted_by_id[evidence_id])
        ]
        if numbers and not all(_supported(number, cited_atoms) for number in numbers):
            violations.append("numeric claim unsupported by cited evidence")
            unsupported.append(claim.claim)
    if any(item.kind == "empty_evidence" for item in accepted):
        forbidden = ("does not exist", "no such", "absent in reality", "现实中不存在")
        if any(term in answer.answer.lower() for term in forbidden):
            violations.append("empty evidence used as real-world absence")
    metric_groups = {
        (str(atom.get("metric") or ""), str(atom.get("unit") or ""))
        for item in accepted
        if item.tool == "effect_numeric_extract"
        for atom in numeric_atoms(item)
        if atom.get("kind") == "effect"
    }
    ranking_terms = ("overall rank", "best overall", "total ranking", "综合排名", "总体排名")
    if len(metric_groups) > 1 and any(term in answer.answer.lower() for term in ranking_terms):
        violations.append("cross-metric effect ranking forbidden")
    unique = tuple(dict.fromkeys(violations))
    return ClaimValidationResult(not unique, unique, tuple(dict.fromkeys(unsupported)))


def _supported(number: float, atoms: list[dict]) -> bool:
    for atom in atoms:
        expected = atom.get("value")
        if isinstance(expected, (int, float)):
            tolerance = max(0.05, abs(float(expected)) * 0.005)
            if abs(number - float(expected)) <= tolerance:
                return True
    return False
