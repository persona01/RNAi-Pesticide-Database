from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .contracts import (
    AnswerPacket,
    EvidenceItem,
    EvidenceUse,
    FactAtom,
    JudgeOutput,
    Task,
    role_supports_binding,
)


def build_answer_packet(
    *,
    question: str,
    tasks: Mapping[str, Task],
    evidence: Iterable[EvidenceItem],
    uses: Iterable[EvidenceUse],
    limitations: Iterable[str] = (),
) -> AnswerPacket:
    """Build the single factual projection consumed by Composer.

    EvidenceItem remains immutable execution output. EvidenceUse decides whether
    that output may support an answer, and FactAtom is the only claim-citable
    projection. This prevents role, coverage, and fact copies from drifting.
    """

    evidence_by_id = {item.id: item for item in evidence}
    retained_uses = tuple(
        item
        for item in uses
        if item.disposition == "accepted"
        and item.role in {"answer", "enrichment"}
        and item.evidence_id in evidence_by_id
    )
    retained_ids = {item.evidence_id for item in retained_uses}
    facts = tuple(
        fact
        for evidence_id in retained_ids
        for fact in fact_atoms(evidence_by_id[evidence_id])
    )
    return AnswerPacket(
        question=question,
        tasks=tuple(task.model_dump(mode="json") for task in tasks.values()),
        uses=retained_uses,
        facts=facts,
        limitations=tuple(dict.fromkeys(str(item) for item in limitations if str(item))),
    )


def fact_atoms(item: EvidenceItem) -> tuple[FactAtom, ...]:
    facts = item.facts or {}
    atoms: list[FactAtom] = []

    total = _first_present(facts, "total_count", "total", "count")
    if _is_number(total):
        atoms.append(_atom(item, "total", "total_count", total))

    returned = _first_present(facts, "returned_count", "row_count")
    if _is_number(returned):
        atoms.append(_atom(item, "returned", "returned_count", returned))

    for index, row in enumerate(_rows(facts), start=1):
        atoms.append(_atom(item, f"row:{index}", "row", row))

    for key, kind in (
        ("ranked_items", "rank_item"),
        ("distribution_items", "distribution_item"),
        ("grouped_items", "derived_group_count"),
        ("grouped_ranked_items", "derived_group_count"),
        ("pairs", "distribution_item"),
        ("pair_items", "distribution_item"),
        ("tuple_items", "distribution_item"),
        ("comparisons", "distribution_item"),
        ("items", "distribution_item"),
        ("records", "row"),
        ("candidates", "canonical_value"),
        ("matches", "text_match"),
        ("effects", "effect_value"),
        ("effect_values", "effect_value"),
        ("effect_records", "effect_value"),
        ("numeric_items", "effect_value"),
        ("dose_values", "dose_value"),
    ):
        values = facts.get(key)
        if not isinstance(values, (list, tuple)):
            continue
        for index, value in enumerate(values, start=1):
            atoms.append(_atom(item, f"{key}:{index}", kind, value))

    # Some tools expose one scalar extracted value rather than a list.
    for key, kind in (
        ("effect_value", "effect_value"),
        ("dose_value", "dose_value"),
        ("canonical_value", "canonical_value"),
    ):
        value = facts.get(key)
        if value not in (None, ""):
            atoms.append(_atom(item, key, kind, value))

    return tuple(_deduplicate(atoms))


def evidence_uses_from_judge(
    evidence: Iterable[EvidenceItem],
    judge: JudgeOutput,
) -> tuple[EvidenceUse, ...]:
    """Project the Judge decision without mutating immutable execution evidence."""

    evidence_by_id = {item.id: item for item in evidence}
    accepted_by_task = {
        task.task_id: set(task.accepted_evidence_ids)
        for task in judge.tasks
    }
    rejected: dict[tuple[str, str], list[str]] = {}
    for task in judge.tasks:
        for rejection in task.rejected_evidence:
            rejected.setdefault(
                (task.task_id, rejection.evidence_id), []
            ).append(rejection.reason_code)

    uses: list[EvidenceUse] = []
    for item in evidence_by_id.values():
        role = (
            "binding"
            if role_supports_binding(item.evidence_role)
            and item.evidence_role != "binding_and_answer_evidence"
            else "answer"
        )
        rejection_reasons = rejected.get((item.task_id, item.id), [])
        if not item.is_valid:
            disposition = "invalid"
        elif (
            role == "answer"
            and item.id in accepted_by_task.get(item.task_id, set())
        ):
            disposition = "accepted"
        elif rejection_reasons:
            disposition = "rejected"
        else:
            disposition = "candidate"
        reasons = [
            *rejection_reasons,
            *([item.reason_code] if item.reason_code else []),
        ]
        uses.append(EvidenceUse(
            evidence_id=item.id,
            task_id=item.task_id,
            role=role,
            disposition=disposition,
            reason_codes=tuple(dict.fromkeys(reasons)),
        ))
    return tuple(uses)


def _atom(
    item: EvidenceItem,
    suffix: str,
    kind: str,
    value: Any,
) -> FactAtom:
    field_concept = ""
    if isinstance(value, dict):
        field_concept = str(
            value.get("field_concept")
            or value.get("matched_field")
            or value.get("field")
            or ""
        )
    return FactAtom(
        id=f"{item.id}:{suffix}",
        evidence_id=item.id,
        task_id=item.task_id,
        kind=kind,
        value=value,
        field_concept=field_concept,
    )


def _rows(facts: Mapping[str, Any]) -> tuple[Any, ...]:
    rows = facts.get("rows")
    return tuple(rows) if isinstance(rows, (list, tuple)) else ()


def _first_present(facts: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in facts and facts[key] is not None:
            return facts[key]
    return None


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _deduplicate(atoms: Iterable[FactAtom]) -> list[FactAtom]:
    seen: set[str] = set()
    result: list[FactAtom] = []
    for atom in atoms:
        if atom.id in seen:
            continue
        seen.add(atom.id)
        result.append(atom)
    return result
