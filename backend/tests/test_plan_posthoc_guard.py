from __future__ import annotations

import sys
import unittest
from pathlib import Path

from pydantic import TypeAdapter, ValidationError


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts import TrustedSlots  # noqa: E402
from services.contracts.plan import FilterSpec, QuerySubplan, SubplanProposal  # noqa: E402
from services.plan_posthoc_guard import PlanPosthocGuard  # noqa: E402
from backend.tests.contract_fixtures import REQUEST_ID, query_plan  # noqa: E402


def trusted_slots():
    return TrustedSlots(
        contract_version="2.0",
        request_id=REQUEST_ID,
        tables=("sigs",),
        filters=(
            {
                "contract_version": "2.0",
                "request_id": REQUEST_ID,
                "column": "Target Gene",
                "operator": "=",
                "value": "CHS1",
                "source_candidate_id": "candidate-gene-1",
            },
        ),
    )


class PlanPosthocGuardTests(unittest.TestCase):
    def test_missing_required_trusted_filter_requests_regeneration(self):
        plan = query_plan().subplan
        result = PlanPosthocGuard().validate(plan, trusted_slots(), request_id=REQUEST_ID)

        self.assertEqual("regenerate", result.status)
        self.assertEqual(1, result.bounded_slot_coverage["missing"])

    def test_accepted_plan_records_provenance_and_coverage(self):
        filter_spec = FilterSpec(
            column="Target Gene",
            operator="=",
            value="CHS1",
            source_candidate_id="candidate-gene-1",
        )
        plan = query_plan(filters=(filter_spec,)).subplan
        result = PlanPosthocGuard().validate(plan, trusted_slots(), request_id=REQUEST_ID)

        self.assertEqual("accept", result.status)
        self.assertEqual(1.0, result.accepted_plan.validation.trusted_slot_coverage)
        self.assertTrue(result.accepted_plan.validation.trusted_filter_fingerprints)

    def test_tool_intent_required_fields_fail_before_guard(self):
        adapter = TypeAdapter(SubplanProposal)
        with self.assertRaises(ValidationError):
            adapter.validate_python(
                {
                    "subplan_id": "p1",
                    "question": "Count",
                    "dependency": "independent",
                    "depends_on": [],
                    "tool": "data.aggregate_records",
                    "intent": "count",
                    "input": {"task_type": "count", "tables": ["sigs"]},
                }
            )

    def test_guard_rejects_unvalidated_dict(self):
        with self.assertRaises(AttributeError):
            PlanPosthocGuard().validate(
                {"tool": "data.query_records"},
                trusted_slots(),
                request_id=REQUEST_ID,
                second_pass=True,
            )

    def test_guard_rejects_entity_consumed_only_as_scope_hint(self):
        slots = TrustedSlots(
            contract_version="2.0",
            request_id=REQUEST_ID,
            tables=("sigs",),
            filters=(),
            entities=(
                {
                    "contract_version": "2.0",
                    "request_id": REQUEST_ID,
                    "entity_type": "species",
                    "canonical_name": "Spodoptera exigua",
                    "source_candidate_id": "candidate-species-1",
                    "required_filter": {
                        "contract_version": "2.0",
                        "request_id": REQUEST_ID,
                        "column": "Target Pest",
                        "operator": "=",
                        "value": "Spodoptera exigua",
                        "source_candidate_id": "candidate-species-1",
                    },
                    "scope_hint": {"tables": ["sigs"], "reason": "species_candidate_table_scope"},
                },
            ),
        )
        plan = query_plan(filters=()).subplan

        result = PlanPosthocGuard().validate(plan, slots, request_id=REQUEST_ID)

        self.assertEqual("regenerate", result.status)
        self.assertEqual("missing_required_entity_filter", result.hard_missing[0]["code"])


if __name__ == "__main__":
    unittest.main()
