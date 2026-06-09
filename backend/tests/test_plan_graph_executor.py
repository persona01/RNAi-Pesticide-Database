from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts import ToolSuccess  # noqa: E402
from services.plan_graph_executor import PlanGraphExecutor  # noqa: E402
from backend.tests.contract_fixtures import REQUEST_ID, clarify_plan, query_plan, summarize_plan  # noqa: E402


def success(plan):
    return ToolSuccess(
        contract_version="2.0",
        request_id=REQUEST_ID,
        tool=plan.subplan.tool,
        result_kind="rows" if plan.subplan.tool.startswith("data.") else "text",
        subplan_id=plan.subplan.subplan_id,
        columns=("id",),
        rows=({"id": plan.subplan.subplan_id},),
    )


class PlanGraphExecutorTests(unittest.TestCase):
    def test_independent_subplans_execute_and_keep_envelope_fields(self):
        plans = [query_plan(subplan_id="p1"), query_plan(subplan_id="p2")]
        results = PlanGraphExecutor(max_workers=2).execute(plans, success)

        self.assertEqual(["p1", "p2"], [item.subplan_id for item in results])
        self.assertEqual(["success", "success"], [item.status for item in results])
        self.assertEqual("p1", results[0].to_normalizer_payload()["subplan_id"])

    def test_result_dependent_waits_for_failed_dependency(self):
        def execute(plan):
            if plan.subplan.subplan_id == "p1":
                raise ValueError("first failed")
            return success(plan)

        plans = [
            query_plan(subplan_id="p1"),
            query_plan(subplan_id="p2", dependency="result_dependent", depends_on=("p1",)),
        ]
        results = PlanGraphExecutor(max_workers=2).execute(plans, execute)

        self.assertEqual("failed", results[0].status)
        self.assertEqual("failed", results[1].status)
        self.assertIn("Dependency not met", results[1].error)

    def test_postprocess_runs_only_after_grounded_dependency(self):
        calls = []

        def execute(plan):
            calls.append(plan.subplan.subplan_id)
            return success(plan)

        results = PlanGraphExecutor(max_workers=1).execute(
            [query_plan(subplan_id="p1"), summarize_plan()],
            execute,
        )
        self.assertEqual(["p1", "p2"], calls)
        self.assertEqual(["success", "success"], [item.status for item in results])

    def test_executor_rejects_proposal_dicts(self):
        with self.assertRaises(TypeError):
            PlanGraphExecutor().execute([{"tool": "assistant.clarify"}])

    def test_formal_non_data_tool_executes(self):
        calls = []
        PlanGraphExecutor(max_workers=1).execute(
            [clarify_plan()],
            lambda plan: calls.append(plan.subplan.tool) or success(plan),
        )
        self.assertEqual(["assistant.clarify"], calls)


if __name__ == "__main__":
    unittest.main()
