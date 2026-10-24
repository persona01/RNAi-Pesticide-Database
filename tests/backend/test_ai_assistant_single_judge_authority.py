from __future__ import annotations

import sys
from pathlib import Path

import pytest


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.ai_assistant.catalog import EvidenceCatalog  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    EvidenceCoverage,
    EvidenceItem,
    EvidenceLineage,
    SessionState,
)
from services.ai_assistant.executor import ToolExecutor  # noqa: E402
from services.ai_assistant.judge import Judge  # noqa: E402
from services.ai_assistant.workflow import AssistantWorkflow, AssistantWorkflowError  # noqa: E402


def _catalog() -> EvidenceCatalog:
    return EvidenceCatalog(
        table_columns={
            table: [str(item["key"]) for item in columns]
            for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
        },
        strict_registry=False,
    )


class _Executor:
    gate_rejection = staticmethod(ToolExecutor.gate_rejection)

    def execute(self, call, *, round_number, evidence_id):
        return EvidenceItem(
            id=evidence_id,
            round=round_number,
            kind="content_evidence",
            evidence_role="answer_evidence",
            status="ok",
            tool=call.tool,
            source_params=call.params,
            summary="The database contains 3 records.",
            facts={"count": 3, "total_count": 3},
            coverage=EvidenceCoverage(executed_tables=("sigs",)),
            lineage=EvidenceLineage(
                task_id=call.task_id,
                tool_call_id=call.id,
            ),
        )


class _Llm:
    def __init__(self, *, judge_id: str, rejected_id: str = ""):
        self.judge_id = judge_id
        self.rejected_id = rejected_id
        self.purposes: list[str] = []
        self.judge_messages = None

    def __call__(self, purpose, messages):
        self.purposes.append(purpose)
        if purpose == "planner":
            return {
                "tasks": [{
                    "id": "q1",
                    "question": "How many records are present?",
                    "goal": "Return the count.",
                    "requirements": {
                        "answer_requirements": [{
                            "kind": "count",
                            "source_clause": "How many records are present?",
                        }],
                    },
                }],
                "tool_intents": [{
                    "id": "count",
                    "task_id": "q1",
                    "tool": "count_records",
                    "argument_intent": {},
                }],
            }
        if purpose == "judge":
            self.judge_messages = messages
            return {
                "tasks": [{
                    "task_id": "q1",
                    "enough": not bool(self.rejected_id),
                    "accepted_evidence_ids": (
                        [] if self.rejected_id else [self.judge_id]
                    ),
                    "rejected_evidence": (
                        [{
                            "evidence_id": self.rejected_id,
                            "reason_code": "wrong_question_part",
                        }]
                        if self.rejected_id else []
                    ),
                    "missing_question_parts": (
                        ["count"] if self.rejected_id else []
                    ),
                }],
                "uncovered_question_parts": [],
            }
        if purpose == "composer":
            return {
                "answer": "The database contains 3 records.",
                "claims": [{
                    "claim": "The database contains 3 records.",
                    "evidence_ids": ["req:e1"],
                }],
                "limitations": [],
                "confidence": "high",
            }
        raise AssertionError(f"unexpected LLM purpose: {purpose}")


def test_workflow_always_calls_llm_judge_and_exposes_stable_evidence_ids():
    llm = _Llm(judge_id="req:e1")
    result = AssistantWorkflow(
        llm_call=llm,
        catalog=_catalog(),
        executor=_Executor(),
        max_rounds=1,
    ).run(
        "How many records are present?",
        request_id="req",
        session_state=SessionState(session_id="req"),
    )

    assert result.terminal == "answer"
    assert llm.purposes[:3] == ["planner", "judge", "composer"]
    assert llm.purposes.count("judge") == 1
    assert "req:e1" in str(llm.judge_messages)
    assert result.judge.accepted_evidence_ids == ("req:e1",)


def test_judge_cannot_promote_binding_evidence_to_answer_evidence():
    def llm_call(purpose, messages):
        assert purpose == "judge"
        return {
            "tasks": [{
                "task_id": "q1",
                "enough": True,
                "accepted_evidence_ids": ["binding:e1"],
                "rejected_evidence": [],
                "missing_question_parts": [],
            }],
            "uncovered_question_parts": [],
        }

    result, _ = Judge(llm_call).run({
        "allowed_answer_evidence_ids_by_task": {"q1": ["answer:e2"]},
        "evidence": [
            {"id": "binding:e1", "evidence_role": "binding_evidence"},
            {"id": "answer:e2", "evidence_role": "answer_evidence"},
        ],
    })

    assert result.tasks[0].accepted_evidence_ids == ()
    assert result.tasks[0].enough is False
    assert result.tasks[0].rejected_evidence[0].evidence_id == "binding:e1"


def test_workflow_rejects_display_id_instead_of_guessing_its_source():
    llm = _Llm(judge_id="E1")
    workflow = AssistantWorkflow(
        llm_call=llm,
        catalog=_catalog(),
        executor=_Executor(),
        max_rounds=1,
    )

    with pytest.raises(AssistantWorkflowError) as exc:
        workflow.run(
            "How many records are present?",
            request_id="req",
            session_state=SessionState(session_id="req"),
        )

    assert exc.value.failure.code == "V16_JUDGE_UNKNOWN_EVIDENCE"


def test_workflow_drops_unknown_rejected_evidence_id():
    """A typo inside the judge's rejected list must not fail the request."""

    llm = _Llm(judge_id="", rejected_id="missing:e9")
    workflow = AssistantWorkflow(
        llm_call=llm,
        catalog=_catalog(),
        executor=_Executor(),
        max_rounds=1,
    )

    try:
        result = workflow.run(
            "How many records are present?",
            request_id="req",
            session_state=SessionState(session_id="req"),
        )
    except AssistantWorkflowError as exc:
        assert exc.failure.code != "V16_JUDGE_UNKNOWN_EVIDENCE"
    else:
        assert result.terminal in {"answer", "insufficient"}
