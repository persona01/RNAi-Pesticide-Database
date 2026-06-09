from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.plan_posthoc_guard import PlanPosthocGuard  # noqa: E402


class AiSimpleConflictProbeTests(unittest.TestCase):
    def test_guard_rejects_second_pass_missing_trusted_filter(self):
        result = PlanPosthocGuard().validate(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs"],
                "filters": [],
                "select": ["Target Pest", "Target Gene", "Reference"],
                "limit": 50,
            },
            {
                "route_prior": {"requires_sql": True},
                "trusted_slots": {
                    "tables": ["sigs"],
                    "filters": [{"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}],
                },
                "semantic_ir": {"shape": "list", "tables": ["sigs"]},
            },
            second_pass=True,
        )

        self.assertEqual("reject", result.status)
        self.assertEqual("missing_trusted_filter", result.hard_missing[0]["code"])

    def test_guard_detects_semantic_shape_conflict(self):
        result = PlanPosthocGuard().validate(
            {
                "tool": "sql_query",
                "task_type": "count",
                "tables": ["sigs"],
                "filters": [],
                "select": [],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                "limit": 1,
            },
            {
                "route_prior": {"requires_sql": True},
                "trusted_slots": {"tables": ["sigs"], "filters": []},
                "semantic_ir": {"shape": "list", "tables": ["sigs"]},
            },
        )

        self.assertEqual("regenerate", result.status)
        self.assertEqual("semantic_shape_conflict", result.conflicts[0]["code"])


if __name__ == "__main__":
    unittest.main()
