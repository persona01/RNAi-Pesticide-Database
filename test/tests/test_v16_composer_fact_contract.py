from __future__ import annotations

import json
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.v16.claim_validator import (  # noqa: E402
    validate_composed_answer,
)
from services.v16.composer import Composer  # noqa: E402
from services.v16.contracts import (  # noqa: E402
    ComposerOutput,
    EvidenceCoverage,
    EvidenceItem,
    EvidenceLineage,
    JudgeOutput,
)


def evidence(
    evidence_id: str = "req:e1",
    *,
    role: str = "answer_evidence",
    facts: dict | None = None,
) -> EvidenceItem:
    return EvidenceItem(
        id=evidence_id,
        round=1,
        kind="content_evidence",
        evidence_role=role,
        status="ok",
        tool="count_records",
        source_params={"table_group": "all_rnai_tables", "scope": []},
        summary="database count",
        facts=facts or {"total": 3},
        coverage=EvidenceCoverage(executed_tables=("sigs",)),
        lineage=EvidenceLineage(task_id="task_1", tool_call_id="intent_1"),
    )


def judge(*accepted_ids: str) -> JudgeOutput:
    return JudgeOutput.model_validate({
        "tasks": [{
            "task_id": "task_1",
            "enough": True,
            "accepted_evidence_ids": list(accepted_ids),
            "rejected_evidence": [],
            "missing_question_parts": [],
        }],
        "uncovered_question_parts": [],
    })


def answer(text: str, evidence_ids: list[str]) -> ComposerOutput:
    return ComposerOutput.model_validate({
        "answer": text,
        "claims": [{"claim": text, "evidence_ids": evidence_ids}],
        "limitations": [],
        "confidence": "high",
    })


def test_unknown_evidence_reference_is_a_hard_violation():
    result = validate_composed_answer(
        answer("The database contains 3 records.", ["req:unknown"]),
        [evidence("req:e1")],
        judge("req:e1"),
    )

    assert not result.valid
    assert "composer cited evidence outside accepted set" in result.hard_violations


def test_unreferenced_binding_evidence_does_not_poison_an_answer():
    result = validate_composed_answer(
        answer("The database contains 3 records.", ["req:e1"]),
        [
            evidence("req:binding", role="binding_evidence"),
            evidence("req:e1"),
        ],
        judge("req:e1"),
    )

    assert result.valid
    assert "composer cited binding evidence" not in result.hard_violations


def test_cited_binding_evidence_is_a_hard_violation():
    result = validate_composed_answer(
        answer("The canonical input is Pxwhite.", ["req:binding"]),
        [evidence("req:binding", role="binding_evidence")],
        judge(),
    )

    assert not result.valid
    assert "composer cited binding evidence" in result.hard_violations


def test_database_numeric_answer_cannot_bypass_validation_with_empty_claims():
    output = ComposerOutput.model_validate({
        "answer": "The database contains 999 records.",
        "claims": [],
        "limitations": [],
        "confidence": "high",
    })

    result = validate_composed_answer(
        output,
        [evidence("req:e1", facts={"total": 3})],
        judge("req:e1"),
    )

    assert not result.valid
    assert "numeric answer fact lacks a cited claim" in result.hard_violations


def test_numeric_claim_must_be_supported_by_its_cited_evidence():
    result = validate_composed_answer(
        answer("The database contains 999 records.", ["req:e1"]),
        [evidence("req:e1", facts={"total": 3})],
        judge("req:e1"),
    )

    assert not result.valid
    assert "numeric claim unsupported by cited evidence" in result.hard_violations


def test_numbered_rank_ordinals_are_not_treated_as_database_values():
    source = evidence(
        "req:e1",
        facts={
            "ranked_items": [
                {"value": "Snf7", "count": 12},
                {"value": "EcR", "count": 5},
            ],
        },
    ).model_copy(update={
        "tool": "top_values",
        "source_params": {"field_concept": "target_gene", "limit": 5},
    })
    output = answer(
        "1. Snf7 (12).\n2. EcR (5).",
        ["req:e1"],
    )

    result = validate_composed_answer(
        output,
        [source],
        judge("req:e1"),
    )

    assert result.valid


def test_conceptual_numeric_answer_without_database_evidence_remains_valid():
    output = ComposerOutput.model_validate({
        "answer": "This explanation uses 3 conceptual stages.",
        "claims": [],
        "limitations": [],
        "confidence": "medium",
    })

    result = validate_composed_answer(output, [], judge())

    assert result.valid
    assert result.hard_violations == ()


def test_validator_reports_violations_without_mutating_composer_output():
    output = answer(
        "The database contains 999 records.",
        ["req:e1"],
    )

    result = validate_composed_answer(
        output,
        [evidence("req:e1", facts={"total": 3})],
        judge("req:e1"),
    )

    assert not result.valid
    assert "numeric claim unsupported by cited evidence" in result.hard_violations
    assert output.answer == "The database contains 999 records."
    assert output.claims[0].claim == "The database contains 999 records."
    assert output.confidence == "high"


def test_composer_has_no_second_llm_repair_entry_point():
    assert not hasattr(Composer, "repair")


def test_composer_ignores_previous_answer_and_repair_violations():
    calls: list[dict] = []

    def llm_call(purpose: str, messages: list[dict]) -> dict:
        calls.append({
            "purpose": purpose,
            "payload": json.loads(messages[1]["content"]),
        })
        return {
            "answer": "The database contains 3 records.",
            "claims": [{
                "claim": "The database contains 3 records.",
                "evidence_ids": ["req:e1"],
            }],
            "limitations": [],
            "confidence": "high",
        }

    Composer(llm_call).run({
        "answer_packet": {
            "question": "How many records are present?",
            "tasks": [],
            "uses": [],
            "facts": [],
            "limitations": [],
        },
        "previous_answer": {"answer": "There are 999 records."},
        "violations": ["unsupported numeric answer"],
    })

    assert len(calls) == 1
    assert "previous_answer" not in calls[0]["payload"]["answer_packet"]
    assert "violations" not in calls[0]["payload"]["answer_packet"]
