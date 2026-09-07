from __future__ import annotations

from typing import Any, Literal

from .contracts import (
    EvidenceItem,
    JudgeOutput,
    Task,
    role_supports_answer,
    role_supports_binding,
)
from .evidence_projection import compact_params, planner_evidence_summary
from .tool_specs import TOOL_SPEC_REGISTRY


Availability = Literal["available", "empty", "failed", "rejected"]


def build_planner_feedback_state(
    original_question: str,
    tasks: dict[str, Task],
    evidence: list[EvidenceItem],
    judge: JudgeOutput,
    failures: dict[str, int],
) -> dict[str, Any]:
    accepted_ids = set(judge.accepted_evidence_ids)
    return {
        "accepted_answer_sources": build_accepted_answer_sources(evidence, accepted_ids),
        "usable_binding_sources": build_usable_binding_sources(evidence),
        "unusable_sources": build_unusable_sources(evidence),
        "coverage_gaps": build_coverage_gaps(judge),
        "execution_failures": build_execution_failures(evidence, failures),
    }


def evidence_availability(item: EvidenceItem) -> Availability:
    if item.status == "page_out_of_range":
        return "available"
    if item.kind == "empty_evidence":
        return "empty"
    if item.kind == "tool_error_evidence":
        return "failed"
    if item.kind == "gate_rejected_evidence":
        return "rejected"
    return "available" if has_usable_values(item) else "empty"


def has_usable_values(item: EvidenceItem) -> bool:
    facts = item.facts or {}
    for key in (
        "rows",
        "records",
        "items",
        "candidates",
        "matches",
        "ranked_items",
        "distribution_items",
        "grouped_ranked_items",
        "tuple_items",
        "effect_records",
        "numeric_items",
        "raw_effect_records",
        "raw_effect_items",
        "comparisons",
    ):
        value = facts.get(key)
        if isinstance(value, (list, tuple)) and len(value) > 0:
            return True
    for key in ("value", "count", "total"):
        if facts.get(key) not in (None, ""):
            return True
    counts = facts.get("counts")
    return isinstance(counts, dict) and bool(counts)


def build_accepted_answer_sources(
    evidence: list[EvidenceItem], accepted_ids: set[str]
) -> list[dict[str, Any]]:
    return [
        {
            **source_summary(item),
            "availability": evidence_availability(item),
        }
        for item in evidence
        if item.id in accepted_ids
        and role_supports_answer(item.evidence_role)
        and item.kind in {"content_evidence", "empty_evidence"}
    ][:10]


def build_usable_binding_sources(evidence: list[EvidenceItem]) -> list[dict[str, Any]]:
    return [
        {
            **source_summary(item),
            "availability": "available",
        }
        for item in evidence
        if role_supports_binding(item.evidence_role)
        and evidence_availability(item) == "available"
    ][:10]


def build_unusable_sources(evidence: list[EvidenceItem]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in evidence:
        availability = evidence_availability(item)
        if availability == "available":
            continue
        if item.evidence_role not in {
            "binding_evidence",
            "answer_evidence",
            "binding_and_answer_evidence",
            "rejected_evidence",
        }:
            continue
        result.append({
            **source_summary(item),
            "availability": availability,
            "row_count": (item.facts or {}).get("row_count"),
            "available_outputs": [],
            "blocked_downstream": [],
        })
    return result[-10:]


def build_coverage_gaps(judge: JudgeOutput) -> list[dict[str, Any]]:
    gaps = [
        {
            "task_id": task.task_id,
            "enough": task.enough,
            "missing_question_parts": list(task.missing_question_parts),
        }
        for task in judge.tasks
        if task.missing_question_parts or not task.enough
    ]
    if judge.uncovered_question_parts:
        gaps.append({
            "task_id": "",
            "enough": False,
            "missing_question_parts": list(judge.uncovered_question_parts),
        })
    return gaps


def build_execution_failures(
    evidence: list[EvidenceItem], failures: dict[str, int]
) -> list[dict[str, Any]]:
    result = [
        {
            "kind": "execution_rejection",
            "task_id": item.task_id,
            "tool_intent_id": item.facts.get("tool_intent_id", item.tool_call_id),
            "tool": item.tool,
            "reason_code": item.reason_code,
            "offending_path": item.facts.get("offending_path", ""),
            "status": item.status,
            "depends_on_evidence_id": dependency_id(item),
        }
        for item in evidence
        if item.kind in {"gate_rejected_evidence", "tool_error_evidence"}
    ]
    result.extend(
        {
            "kind": "repeated_failure",
            "fingerprint": key,
            "count": value,
        }
        for key, value in failures.items()
    )
    return result[-12:]


def source_summary(item: EvidenceItem) -> dict[str, Any]:
    spec = TOOL_SPEC_REGISTRY.get(item.tool)
    return {
        "evidence_id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "evidence_role": item.evidence_role,
        "is_valid": item.is_valid,
        "summary": item.summary,
        "outputs": tuple((spec.output_slots or {}).keys()) if spec else (),
        "preview_values": planner_evidence_summary(item).get("preview_values", []),
        "source_params": compact_params(item.source_params),
        "reason_code": item.reason_code,
        "status": item.status,
        "total_count": (item.facts or {}).get("total_count"),
        "returned_count": (item.facts or {}).get("returned_count"),
        "offset": (item.facts or {}).get("offset"),
        "has_more": (item.facts or {}).get("has_more"),
        "is_truncated": (item.facts or {}).get("is_truncated"),
    }


def dependency_id(item: EvidenceItem) -> str:
    facts = item.facts or {}
    diagnostics = facts.get("diagnostics") if isinstance(facts.get("diagnostics"), dict) else {}
    direct = diagnostics.get("depends_on_evidence_id") or facts.get("depends_on_evidence_id")
    if direct:
        return str(direct)
    return first_value_from_evidence_id(item.source_params)


def first_value_from_evidence_id(value: Any) -> str:
    if isinstance(value, dict):
        ref = value.get("value_from_evidence")
        if isinstance(ref, dict) and ref.get("evidence_id"):
            return str(ref["evidence_id"])
        for item in value.values():
            found = first_value_from_evidence_id(item)
            if found:
                return found
    if isinstance(value, (list, tuple)):
        for item in value:
            found = first_value_from_evidence_id(item)
            if found:
                return found
    return ""

