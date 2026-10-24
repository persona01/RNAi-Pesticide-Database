from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_assistant.answer_packet import evidence_uses_from_judge  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    AnswerRequirement,
    EvidenceItem,
    EvidenceLineage,
    JudgeOutput,
    TaskRequirementContract,
)
from services.ai_assistant.evidence_requirement_coverage import (  # noqa: E402
    evaluate_task_requirements,
)


def evidence(
    *,
    evidence_id: str = "e1",
    tool: str,
    facts: dict,
    status: str = "ok",
    kind: str = "content_evidence",
    source_params: dict | None = None,
    evidence_role: str = "answer_evidence",
) -> EvidenceItem:
    return EvidenceItem(
        id=evidence_id,
        round=1,
        kind=kind,
        evidence_role=evidence_role,
        status=status,
        tool=tool,
        source_params=source_params or {},
        summary="test evidence",
        facts=facts,
        lineage=EvidenceLineage(task_id="q1", tool_call_id=f"call-{evidence_id}"),
    )


def evaluate(contract: TaskRequirementContract, items: list[EvidenceItem], **kwargs):
    return evaluate_task_requirements(contract, items, task_id="q1", **kwargs)


class TaskRequirementContractTests(unittest.TestCase):
    def test_zero_count_is_complete_answer_evidence(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="count"),),
        )

        result = evaluate(
            contract,
            [evidence(tool="count_records", facts={"total": 0})],
        )

        self.assertTrue(result.enough)
        self.assertEqual("complete", result.coverage)
        self.assertEqual(("e1",), result.accepted_evidence_ids)

    def test_field_value_requirement_can_be_partially_covered(self):
        contract = TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="field_values",
                    field_concepts=("phenotypic_result", "relative_mrna_level"),
                ),
            ),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    tool="rows_by_filters",
                    source_params={"field_concepts": ["phenotypic_result"]},
                    facts={
                        "rows": [{
                            "id": "RNAI_SIGS_00001",
                            "phenotypic_result": "80% mortality",
                        }]
                    },
                )
            ],
        )

        self.assertFalse(result.enough)
        self.assertEqual("partial", result.coverage)
        self.assertEqual(
            ("relative_mrna_level",),
            result.answer_assessments[0].missing_field_concepts,
        )
        self.assertEqual(("e1",), result.partial_evidence_ids)

    def test_grounding_is_not_an_answer_sufficiency_requirement(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="count"),),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    evidence_id="binding-1",
                    tool="entity_value_search",
                    facts={"candidates": [{"canonical": "Plutella xylostella"}]},
                    evidence_role="binding_evidence",
                ),
                evidence(
                    evidence_id="answer-1",
                    tool="count_records",
                    facts={"total": 4},
                ),
            ],
        )

        self.assertTrue(result.enough)
        self.assertEqual(("answer-1",), result.accepted_evidence_ids)

    def test_failed_evidence_is_invalid_and_cannot_cover_an_answer(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="count"),),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    tool="count_records",
                    facts={"total": 4},
                    status="failed",
                    kind="tool_error_evidence",
                )
            ],
        )

        self.assertFalse(result.enough)
        self.assertEqual(("e1",), result.invalid_evidence_ids)

    def test_empty_record_set_is_complete_when_total_is_zero(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="record_set"),),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    tool="rows_by_filters",
                    facts={"rows": [], "returned_count": 0, "total_count": 0},
                    status="empty",
                    kind="empty_evidence",
                )
            ],
        )

        self.assertTrue(result.enough)

    def test_distribution_and_ranking_outputs_cover_their_requirements(self):
        distribution = TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="distribution",
                    field_concepts=("pest_order",),
                ),
            ),
        )
        ranking = TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="ranking",
                    field_concepts=("target_gene",),
                ),
            ),
        )

        distribution_result = evaluate(
            distribution,
            [
                evidence(
                    tool="value_distribution",
                    source_params={"field_concept": "pest_order"},
                    facts={
                        "field_concept": "pest_order",
                        "distribution_items": [
                            {"value": "Lepidoptera", "count": 12, "share": 0.6}
                        ],
                    },
                )
            ],
        )
        ranking_result = evaluate(
            ranking,
            [
                evidence(
                    tool="top_values",
                    source_params={"field_concept": "target_gene"},
                    facts={
                        "field_concept": "target_gene",
                        "ranked_items": [{"value": "Snf7", "count": 11}],
                    },
                )
            ],
        )

        self.assertTrue(distribution_result.enough)
        self.assertTrue(ranking_result.enough)

    def test_one_sided_comparison_is_partial_not_complete(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="comparison"),),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    tool="compare_count_between_scopes",
                    facts={"comparisons": [{"scope_index": 0, "total": 8}]},
                )
            ],
        )

        self.assertFalse(result.enough)
        self.assertEqual("partial", result.coverage)

    def test_empty_canonical_search_does_not_complete_mapping(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="canonical_mapping"),),
        )
        result = evaluate(
            contract,
            [evidence(tool="entity_value_search", facts={"candidates": []})],
        )

        self.assertFalse(result.enough)

    def test_boundary_response_requires_an_explicit_boundary_fact(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="boundary_response"),),
        )
        result = evaluate(
            contract,
            [
                evidence(
                    tool="boundary_response",
                    facts={
                        "boundary_response": (
                            "This database does not contain weather data."
                        )
                    },
                )
            ],
        )

        self.assertTrue(result.enough)

    def test_external_invalid_observation_rejects_evidence(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="count"),),
        )
        result = evaluate(
            contract,
            [evidence(tool="count_non_empty_field", facts={"count": 9})],
            validity_observations={"e1": {"field_alignment": "invalid"}},
        )

        self.assertFalse(result.enough)
        self.assertEqual(("e1",), result.invalid_evidence_ids)

    def test_complete_subrequirement_is_preserved_until_task_is_complete(self):
        contract = TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(kind="count"),
                AnswerRequirement(
                    kind="field_values",
                    field_concepts=("phenotypic_result",),
                ),
            ),
        )
        result = evaluate(
            contract,
            [evidence(tool="count_records", facts={"total": 5})],
        )

        self.assertFalse(result.enough)
        self.assertEqual(("complete", "none"), tuple(
            item.coverage for item in result.answer_assessments
        ))
        self.assertEqual((1,), result.unresolved_answer_requirement_indexes)

    def test_judge_rejection_does_not_mutate_execution_evidence(self):
        source = evidence(tool="count_records", facts={"total": 5})
        judge = JudgeOutput.model_validate({
            "tasks": [{
                "task_id": "q1",
                "enough": False,
                "accepted_evidence_ids": [],
                "rejected_evidence": [{
                    "evidence_id": "e1",
                    "reason_code": "scope_mismatch",
                }],
                "missing_question_parts": ["scope"],
            }],
        })

        uses = evidence_uses_from_judge([source], judge)

        self.assertTrue(source.is_valid)
        self.assertEqual("rejected", uses[0].disposition)

    def test_empty_field_query_is_a_complete_supported_answer(self):
        contract = TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="field_values",
                    field_concepts=("phenotypic_result",),
                ),
            ),
        )
        source = evidence(
            tool="rows_by_filters",
            source_params={"field_concepts": ["phenotypic_result"]},
            facts={
                "rows": [],
                "row_count": 0,
                "returned_count": 0,
                "total_count": 0,
                "offset": 0,
            },
            status="empty",
            kind="empty_evidence",
        )

        result = evaluate(contract, [source])

        self.assertTrue(result.enough)
        self.assertEqual(("e1",), result.accepted_evidence_ids)

    def test_out_of_range_page_is_partial_not_database_absence(self):
        contract = TaskRequirementContract(
            answer_requirements=(AnswerRequirement(kind="record_set"),),
        )
        source = evidence(
            tool="rows_by_filters",
            facts={
                "rows": [],
                "row_count": 0,
                "returned_count": 0,
                "total_count": 7,
                "offset": 20,
            },
            status="page_out_of_range",
        )

        result = evaluate(contract, [source])

        self.assertFalse(result.enough)
        self.assertEqual("partial", result.coverage)
        self.assertEqual(("e1",), result.partial_evidence_ids)


if __name__ == "__main__":
    unittest.main()
