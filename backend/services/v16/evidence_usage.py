from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any, Literal

from .contracts import Task, ToolCall


EvidenceRole = Literal[
    "binding_evidence",
    "answer_evidence",
    "binding_and_answer_evidence",
    "rejected_evidence",
]

VALUE_TOOLS = frozenset({
    "entity_value_search",
    "gene_value_search",
    "enum_value_search",
    "reference_value_search",
})


def build_evidence_roles(
    tasks: Mapping[str, Task],
    calls: tuple[ToolCall, ...],
    intent_evidence_ids: Mapping[str, str],
) -> dict[str, EvidenceRole]:
    """Derive each successful call's immutable evidence role.

    A value lookup used as an input to another call is binding evidence.  An
    unreferenced value lookup is answer evidence only for a canonical-mapping
    task.  Database retrieval and aggregation calls are answer evidence.  The
    result depends only on the task contract and execution graph; no LLM stage
    can promote a binding result later.
    """

    evidence_id_by_call_id = {
        call.id: str(intent_evidence_ids.get(call.id) or "")
        for call in calls
    }
    referenced_evidence_ids = _referenced_evidence_ids(calls)
    referenced_call_ids = {
        call_id
        for call_id, evidence_id in evidence_id_by_call_id.items()
        if evidence_id and evidence_id in referenced_evidence_ids
    }
    return {
        call.id: _role_for_call(call, tasks, referenced_call_ids)
        for call in calls
    }


def default_evidence_role(call: ToolCall) -> EvidenceRole:
    """Safe role when a call is executed outside a compiled execution graph."""

    return "binding_evidence" if call.tool in VALUE_TOOLS else "answer_evidence"


def _role_for_call(
    call: ToolCall,
    tasks: Mapping[str, Task],
    referenced_call_ids: set[str],
) -> EvidenceRole:
    if call.tool not in VALUE_TOOLS:
        return "answer_evidence"
    task = tasks.get(call.task_id)
    answers_mapping = task is not None and any(
        requirement.kind == "canonical_mapping"
        for requirement in task.requirements.answer_requirements
    )
    if call.id in referenced_call_ids:
        return (
            "binding_and_answer_evidence"
            if answers_mapping
            else "binding_evidence"
        )
    if answers_mapping:
        return "answer_evidence"
    return "binding_evidence"


def _referenced_evidence_ids(calls: Iterable[ToolCall]) -> set[str]:
    result: set[str] = set()
    for call in calls:
        result.update(_walk_value_from_evidence(call.params))
    return result


def _walk_value_from_evidence(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        ref = value.get("value_from_evidence")
        if isinstance(ref, dict):
            evidence_id = str(ref.get("evidence_id") or "").strip()
            if evidence_id:
                yield evidence_id
        for item in value.values():
            yield from _walk_value_from_evidence(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk_value_from_evidence(item)
