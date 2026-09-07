from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.v16.catalog import V16EvidenceCatalog  # noqa: E402
from services.v16.contracts import Task, ToolCall, UserConstraints  # noqa: E402
from services.v16.gate import V16Gate  # noqa: E402


def _gate() -> V16Gate:
    return V16Gate(
        V16EvidenceCatalog(
            table_columns={
                table: [str(item["key"]) for item in columns]
                for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
            },
            strict_registry=False,
        )
    )


def _evaluate(call: ToolCall, **overrides):
    values = {
        "completed_evidence": set(),
        "current_round_evidence": set(),
        "completed_tasks": set(),
        "tasks": {"q1": Task(id="q1", question="q", goal="g")},
        "seen_fingerprints": set(),
        "constraints": UserConstraints(),
    }
    values.update(overrides)
    return _gate().evaluate(call, **values)


def test_gate_does_not_reinterpret_entity_values_or_require_grounding():
    result = _evaluate(
        ToolCall(
            id="c1",
            task_id="q1",
            tool="count_records",
            params={
                "scope": [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "diamondback moth",
                }]
            },
        )
    )

    assert result.allowed


def test_gate_only_enforces_runtime_dependency_and_admission_state():
    call = ToolCall(
        id="c1",
        task_id="q1",
        tool="count_records",
        params={
            "scope": [{
                "field_concept": "target_pest",
                "operator": "eq",
                "value_from_evidence": {
                    "evidence_id": "req:e1",
                    "path": "candidates.0.value",
                },
            }]
        },
    )

    blocked = _evaluate(call)
    assert not blocked.allowed
    assert blocked.reason_code == "dependency_not_ready"

    allowed = _evaluate(call, completed_evidence={"req:e1"})
    assert allowed.allowed

    denied = _evaluate(
        call,
        completed_evidence={"req:e1"},
        constraints=UserConstraints(no_database=True),
    )
    assert not denied.allowed
    assert denied.decision == "hard_reject"
