from __future__ import annotations

import sys
import unittest
from pathlib import Path

from pydantic import TypeAdapter, ValidationError


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts import PlanProposal, RetrievalEvidence, TrustedSlots  # noqa: E402
from services.contracts.plan import SubplanProposal  # noqa: E402
from services.plan_posthoc_guard import PlanPosthocGuard  # noqa: E402
from services.sql_builder import SqlBuilder  # noqa: E402
from services.tool_executor import ToolExecutor  # noqa: E402


class AiContractsV2Tests(unittest.TestCase):
    def test_index_candidate_to_compiled_query_preserves_semantics_and_provenance(self):
        candidate_id = "candidate-gene-1"
        evidence = RetrievalEvidence(
            contract_version="2.0",
            request_id="req-1",
            query_surface={"text_hash": "abc"},
            table_hints=("sigs",),
            candidates=(
                {
                    "contract_version": "2.0",
                    "request_id": "req-1",
                    "candidate_id": candidate_id,
                    "source": "gene_index",
                    "score": 1.0,
                    "matched_text": "CHS1",
                    "canonical_value": "CHS1",
                    "matched_field": "Target Gene",
                    "table_scope": ["sigs"],
                    "index_version": "2026-06-09",
                },
            ),
        )
        trusted = TrustedSlots(
            contract_version="2.0",
            request_id="req-1",
            tables=("sigs",),
            filters=(
                {
                    "contract_version": "2.0",
                    "request_id": "req-1",
                    "column": "Target Gene",
                    "operator": "=",
                    "value": "CHS1",
                    "source_candidate_id": candidate_id,
                },
            ),
        )
        proposal = PlanProposal.model_validate(
            {
                "contract_version": "2.0",
                "request_id": "req-1",
                "plan_type": "single",
                "goal": "List matching genes",
                "shared_scope": {},
                "subplans": [
                    {
                        "subplan_id": "p1",
                        "question": "List CHS1 records",
                        "dependency": "independent",
                        "depends_on": [],
                        "tool": "data.query_records",
                        "intent": "list",
                        "input": {
                            "task_type": "list",
                            "tables": ["sigs"],
                            "filters": [
                                {
                                    "column": "Target Gene",
                                    "operator": "=",
                                    "value": "CHS1",
                                    "source_candidate_id": candidate_id,
                                }
                            ],
                            "select": ["Target Gene"],
                        },
                    }
                ],
                "merge_plan": {},
            }
        )
        guarded = PlanPosthocGuard(sql_builder=SqlBuilder()).validate(
            proposal.subplans[0],
            trusted,
            request_id="req-1",
        )
        compiled = SqlBuilder().build(guarded.accepted_plan)

        self.assertEqual(("sigs",), evidence.candidates[0].table_scope)
        self.assertEqual(candidate_id, trusted.filters[0].source_candidate_id)
        self.assertEqual(candidate_id, proposal.subplans[0].input.filters[0].source_candidate_id)
        self.assertEqual("p1", compiled.source_plan_id)
        self.assertEqual(("CHS1",), compiled.params)
        self.assertEqual(guarded.accepted_plan.validation.trusted_filter_fingerprints, compiled.applied_filter_fingerprints)

    def test_proposal_cannot_enter_executor(self):
        proposal = TypeAdapter(SubplanProposal).validate_python(
            {
                "subplan_id": "p1",
                "question": "Clarify",
                "dependency": "independent",
                "depends_on": [],
                "tool": "assistant.clarify",
                "intent": "clarify",
                "input": {"task_type": "clarify", "message": "Choose one."},
            }
        )
        with self.assertRaises(TypeError):
            ToolExecutor().execute(proposal)

    def test_contract_rejects_missing_version_and_top_level_business_fields(self):
        with self.assertRaises(ValidationError):
            PlanProposal.model_validate(
                {
                    "request_id": "req-1",
                    "plan_type": "single",
                    "goal": "bad",
                    "shared_scope": {},
                    "subplans": [],
                    "merge_plan": {},
                    "tables": ["sigs"],
                }
            )


if __name__ == "__main__":
    unittest.main()
