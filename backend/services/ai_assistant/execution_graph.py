from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import ToolCall, ToolIntent


@dataclass(frozen=True)
class ExecutionNode:
    intent: ToolIntent
    call: ToolCall
    evidence_id: str
    dependency_evidence_ids: frozenset[str]


def build_execution_nodes(
    intents: tuple[ToolIntent, ...],
    calls: dict[str, ToolCall],
    evidence_ids: dict[str, str],
) -> list[ExecutionNode]:
    nodes = []
    for intent in intents:
        call = calls.get(intent.id)
        if call is None:
            continue
        dependencies = value_dependencies(call.params)
        nodes.append(ExecutionNode(
            intent=intent,
            call=call,
            evidence_id=evidence_ids[intent.id],
            dependency_evidence_ids=frozenset(dependencies),
        ))
    return nodes


def ready_nodes(nodes: list[ExecutionNode], completed_evidence: set[str]) -> list[ExecutionNode]:
    return [
        node for node in nodes
        if node.dependency_evidence_ids.issubset(completed_evidence)
    ]


def value_dependencies(value: Any) -> set[str]:
    dependencies: set[str] = set()
    if isinstance(value, dict):
        reference = value.get("value_from_evidence")
        if isinstance(reference, dict) and reference.get("evidence_id"):
            dependencies.add(str(reference["evidence_id"]))
        for item in value.values():
            dependencies.update(value_dependencies(item))
    elif isinstance(value, (list, tuple)):
        for item in value:
            dependencies.update(value_dependencies(item))
    return dependencies
