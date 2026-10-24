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
    role_supports_answer,
)
from .evidence_projection import WORKBENCH_TOOLS, evidence_unit_metadata


def build_answer_packet(
    *,
    question: str,
    tasks: Mapping[str, Task],
    evidence: Iterable[EvidenceItem],
    uses: Iterable[EvidenceUse],
    limitations: Iterable[str] = (),
    report_mode: bool = False,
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
        and evidence_by_id[item.evidence_id].is_valid
        and role_supports_answer(evidence_by_id[item.evidence_id].evidence_role)
        and item.task_id == evidence_by_id[item.evidence_id].task_id
    )
    retained_ids = tuple(dict.fromkeys(item.evidence_id for item in retained_uses))
    facts = tuple(
        (FactAtom.model_validate({**fact.model_dump(mode="json"), "metadata": evidence_unit_metadata(
            evidence_by_id[evidence_id], fact.value, fact.id.removeprefix(evidence_id + ":")
        )}) if report_mode and not fact.metadata else fact)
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

    if item.tool in WORKBENCH_TOOLS:
        atoms.extend(_atom(item, f"row:{index}", "row", row)
                     for index, row in enumerate(_rows(facts), start=1))
        atoms.append(_atom(item, "search_scope", "row", {
            "tool": item.tool, "count_unit": "evidence_unit",
            "returned_count": facts.get("returned_count"), "total_count": facts.get("total_count"),
            "offset": facts.get("offset", 0), "has_more": facts.get("has_more", False),
            "warnings": facts.get("warnings", []),
        }))
        return tuple(atoms)

    if item.tool == "graph_evidence_query":
        # The graph count is not a count of database records. Keep its scope
        # attached even though Composer receives only FactAtoms, not ToolCalls.
        atoms.append(_atom(item, "graph_scope", "row", {
            "tool": item.tool, "count_unit": "evidence_unit",
            "total_count": facts.get("total_count"), "returned_count": facts.get("returned_count"),
            "anchor_refs": item.source_params.get("anchor_refs", []),
            "path_template_id": item.source_params.get("path_template_id"),
            "scope": item.source_params.get("scope", []),
            "graph_scope": "published_public_records", "warnings": facts.get("warnings", []),
            "limitations": "Only published public evidence matching these anchors and the registered path; absence is not database-wide absence.",
        }))
        atoms.extend(_atom(item, f"row:{index}", "row", row)
                     for index, row in enumerate(_rows(facts), start=1))
        return tuple(atoms)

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
    *,
    structural_ids: frozenset[str] = frozenset(),
) -> tuple[EvidenceUse, ...]:
    """Project the Judge decision without mutating immutable execution evidence.

    ``structural_ids`` are evidence items whose fields and scope already satisfy
    a declared answer requirement even though the Judge did not approve them.
    They are accepted as a fallback so a completed database query is not thrown
    away; the caller records the fallback as a limitation.
    """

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
        judge_accepted = item.id in accepted_by_task.get(item.task_id, set())
        structural = (
            role == "answer"
            and item.id in structural_ids
            and item.is_valid
        )
        if not item.is_valid:
            disposition = "invalid"
        elif role == "answer" and judge_accepted:
            disposition = "accepted"
        elif structural:
            disposition = "accepted"
        elif rejection_reasons:
            disposition = "rejected"
        else:
            disposition = "candidate"
        reasons = [
            *rejection_reasons,
            *([item.reason_code] if item.reason_code else []),
            *(["structural_fallback"] if structural and not judge_accepted else []),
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
        metadata=({**evidence_unit_metadata(item, value, suffix),
                   "scope_only": suffix in {"graph_scope", "search_scope"}}
                  if item.tool in WORKBENCH_TOOLS or item.tool == "graph_evidence_query" else {}),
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
