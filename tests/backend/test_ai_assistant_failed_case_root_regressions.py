from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_assistant.sql_templates import normalized_text_terms
from services.ai_assistant.contracts import (
    AnswerRequirement,
    EvidenceItem,
    EvidenceLineage,
    TaskRequirementContract,
)
from services.ai_assistant.evidence_requirement_coverage import evaluate_task_requirements


class FailedCaseRootRegressions(unittest.TestCase):
    def test_text_search_drops_test_harness_meta_words(self):
        self.assertEqual(
            ("field", "trial"),
            normalized_text_terms("field trial evidence"),
        )

    def test_phrase_direction_uses_same_meaning_bearing_terms(self):
        left = set(normalized_text_terms("increase in mortality"))
        right = set(normalized_text_terms("mortality increased"))
        self.assertEqual({"increase", "mortality"}, left)
        self.assertEqual({"increase", "mortality"}, right)

    def test_two_table_distributions_jointly_satisfy_one_comparison(self):
        requirement = AnswerRequirement(
            kind="comparison",
            field_concepts=("rna_type",),
            source_sets=("sigs_only", "higs_only"),
        )
        items = [
            EvidenceItem(
                id=f"e{index}",
                round=1,
                kind="content_evidence",
                status="ok",
                tool="value_distribution",
                source_params={
                    "table_group": source,
                    "field_concept": "rna_type",
                },
                summary="distribution",
                facts={"distribution_items": [{"value": "dsRNA", "count": count}]},
                lineage=EvidenceLineage(task_id="q1", tool_call_id=f"ti{index}"),
            )
            for index, (source, count) in enumerate(
                (("sigs_only", 10), ("higs_only", 5)),
                start=1,
            )
        ]
        evaluation = evaluate_task_requirements(
            TaskRequirementContract(
                answer_requirements=(requirement,),
            ),
            items,
            task_id="q1",
        )
        self.assertTrue(evaluation.enough)


if __name__ == "__main__":
    unittest.main()
