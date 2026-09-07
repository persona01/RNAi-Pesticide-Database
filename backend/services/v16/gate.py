from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from .catalog import V16EvidenceCatalog
from .contracts import GateResult, Task, ToolCall, UserConstraints
from .tool_specs import TOOL_SPEC_REGISTRY


DB_TOOLS = frozenset(TOOL_SPEC_REGISTRY.names())


class V16Gate:
    """Runtime admission gate for already compiled tool calls.

    Field, schema, normalization, and semantic validation belong to Compiler.
    This Module only protects execution-time state.
    """

    def __init__(self, _catalog: V16EvidenceCatalog):
        pass

    def evaluate(
        self,
        call: ToolCall,
        *,
        completed_evidence: set[str],
        current_round_evidence: set[str],
        completed_tasks: set[str],
        tasks: dict[str, Task],
        seen_fingerprints: set[str],
        constraints: UserConstraints,
    ) -> GateResult:
        if constraints.no_database and call.tool in DB_TOOLS:
            return self.reject(
                call,
                "dependency_not_ready",
                "constraints.no_database",
                hard=True,
            )
        task = tasks.get(call.task_id)
        if task and any(dep not in completed_tasks for dep in task.depends_on):
            return self.reject(call, "dependency_not_ready", "task.depends_on")
        if call_fingerprint(call) in seen_fingerprints:
            return self.reject(call, "duplicate_tool_call", "tool_call")
        ready_evidence = completed_evidence | current_round_evidence
        for evidence_id in dependency_evidence_ids(call.params):
            if evidence_id not in ready_evidence:
                return self.reject(
                    call,
                    "dependency_not_ready",
                    "params.value_from_evidence",
                )
        return GateResult(
            tool_call_id=call.id,
            allowed=True,
            normalized_call=call,
        )

    @staticmethod
    def reject(
        call: ToolCall,
        reason: str,
        path: str,
        *,
        hard: bool = False,
    ) -> GateResult:
        return GateResult(
            tool_call_id=call.id,
            allowed=False,
            decision="hard_reject" if hard else "repairable",
            reason_code=reason,
            offending_path=path,
        )


def dependency_evidence_ids(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        reference = value.get("value_from_evidence")
        if isinstance(reference, dict):
            evidence_id = str(reference.get("evidence_id") or "").strip()
            if evidence_id:
                yield evidence_id
        for child in value.values():
            yield from dependency_evidence_ids(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            yield from dependency_evidence_ids(child)


def call_fingerprint(call: ToolCall) -> str:
    return json.dumps(
        {"task_id": call.task_id, "tool": call.tool, "params": call.params},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
