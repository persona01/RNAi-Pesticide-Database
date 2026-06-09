from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.plan_graph_executor import PlanGraphExecutor  # noqa: E402


class PlanGraphExecutorTests(unittest.TestCase):
    def test_independent_subplans_execute_and_keep_envelope_fields(self):
        def execute(plan):
            return SimpleNamespace(tool="sql_query", rows=[{"id": plan["id"]}], columns=["id"], row_count=1, warnings=[])

        plans = [
            {"id": "p1", "question": "one", "dependency": "independent", "tool": "sql_query"},
            {"id": "p2", "question": "two", "dependency": "independent", "tool": "sql_query"},
        ]

        results = PlanGraphExecutor(max_workers=2).execute(plans, execute)

        self.assertEqual(["p1", "p2"], [item.subplan_id for item in results])
        self.assertEqual(["success", "success"], [item.status for item in results])
        self.assertEqual([1, 1], [item.row_count for item in results])
        self.assertEqual("p1", results[0].to_normalizer_payload()["subplan_id"])

    def test_result_dependent_waits_for_failed_dependency(self):
        def execute(plan):
            if plan["id"] == "p1":
                raise ValueError("first failed")
            return SimpleNamespace(tool="sql_query", rows=[], columns=[], row_count=0, warnings=[])

        plans = [
            {"id": "p1", "question": "one", "dependency": "independent", "tool": "sql_query"},
            {"id": "p2", "question": "two", "dependency": "result_dependent", "depends_on": ["p1"], "tool": "sql_query"},
        ]

        results = PlanGraphExecutor(max_workers=2).execute(plans, execute)

        self.assertEqual("failed", results[0].status)
        self.assertEqual("failed", results[1].status)
        self.assertIn("Dependency not met", results[1].error)

    def test_postprocess_subplan_does_not_execute_sql(self):
        calls = []

        def execute(plan):
            calls.append(plan["id"])
            return SimpleNamespace(tool="sql_query", rows=[{}], columns=[], row_count=1, warnings=[])

        plans = [
            {"id": "p1", "question": "one", "dependency": "independent", "tool": "sql_query"},
            {"id": "p2", "question": "summarize", "dependency": "postprocess_dependent", "depends_on": ["p1"], "tool": "answer"},
        ]

        results = PlanGraphExecutor(max_workers=1).execute(plans, execute)

        self.assertEqual(["p1"], calls)
        self.assertEqual("success", results[0].status)
        self.assertEqual("postprocess", results[1].status)

    def test_new_tool_name_executes_through_callback(self):
        calls = []

        def execute(plan):
            calls.append(plan["tool"])
            return SimpleNamespace(tool=plan["tool"], rows=[], columns=[], row_count=0, warnings=[])

        plans = [
            {"id": "p1", "question": "clarify", "dependency": "independent", "tool": "assistant.clarify"},
        ]

        results = PlanGraphExecutor(max_workers=1).execute(plans, execute)

        self.assertEqual(["assistant.clarify"], calls)
        self.assertEqual("success", results[0].status)


if __name__ == "__main__":
    unittest.main()
