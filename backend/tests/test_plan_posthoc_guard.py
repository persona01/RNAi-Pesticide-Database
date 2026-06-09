from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.plan_posthoc_guard import PlanPosthocGuard  # noqa: E402


class PlanPosthocGuardTests(unittest.TestCase):
    def test_missing_required_trusted_filter_requests_regeneration(self):
        guard = PlanPosthocGuard()

        result = guard.validate(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["higs"],
                "filters": [],
                "select": ["Target Gene"],
                "limit": 50,
            },
            evidence={
                "route_prior": {"requires_sql": True},
                "trusted_slots": {
                    "tables": ["higs"],
                    "filters": [{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
                },
                "semantic_ir": {"shape": "list", "tables": ["higs"]},
            },
        )

        self.assertEqual("regenerate", result.status)
        self.assertEqual(1, result.bounded_slot_coverage["missing"])
        self.assertEqual("Target Gene", result.bounded_slot_coverage["missing_slots"][0]["column"])

    def test_accepted_plan_records_full_bounded_slot_coverage(self):
        guard = PlanPosthocGuard()

        result = guard.validate(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["higs"],
                "filters": [{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
                "select": ["Target Gene"],
                "limit": 50,
            },
            evidence={
                "route_prior": {"requires_sql": True},
                "trusted_slots": {
                    "tables": ["higs"],
                    "filters": [{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
                },
                "semantic_ir": {"shape": "list", "tables": ["higs"]},
            },
        )

        self.assertEqual("accept", result.status)
        self.assertEqual(1.0, result.bounded_slot_coverage["coverage_rate"])
        self.assertEqual([], result.hard_missing)


if __name__ == "__main__":
    unittest.main()
