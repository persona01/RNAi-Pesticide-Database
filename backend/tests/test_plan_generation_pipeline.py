from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.pipeline_context import PipelineContext  # noqa: E402
from services.plan_generation_pipeline import PlanGenerationPipeline  # noqa: E402


def _data_plan(plan_id: str = "p1") -> dict:
    return {
        "subplan_id": plan_id,
        "question": "List target genes",
        "dependency": "independent",
        "depends_on": [],
        "tool": "data.query_records",
        "intent": "list",
        "input": {
            "task_type": "list",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
            "limit": 50,
        },
    }

def _single_plan(subplan=None) -> dict:
    return {
        "plan_type": "single",
        "goal": "list target genes",
        "shared_scope": {},
        "subplans": [subplan or _data_plan()],
        "merge_plan": {},
    }


def _context() -> PipelineContext:
    ctx = PipelineContext(query="List target genes")
    ctx.route_prior = {"capability": "database_query", "requires_sql": True, "tables": ["higs"]}
    ctx.trusted_constraints = {"tables": ["higs"], "filters": []}
    return ctx


class PlanGenerationPipelineTests(unittest.TestCase):
    def test_accepts_formal_single_plan(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: _single_plan())

        result = pipeline.run(_context())

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual("data.query_records", result.accepted_plan.subplan.tool)
        self.assertEqual(("higs",), result.accepted_plan.subplan.input.tables)

    def test_rejects_legacy_tool_name(self):
        legacy = _data_plan()
        legacy["tool"] = "sql_query"
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: _single_plan(legacy))

        result = pipeline.run(_context())

        self.assertFalse(result.success)
        self.assertFalse(result.accepted_plan)

    def test_preserves_multi_plan_dependencies(self):
        second = {
            "subplan_id": "p2",
            "question": "Summarize",
            "dependency": "postprocess_dependent",
            "depends_on": ["p1"],
            "tool": "assistant.summarize_results",
            "intent": "explain",
            "input": {"task_type": "explain", "text": "Summarize grounded results."},
        }
        raw = {
            "plan_type": "multi",
            "goal": "list",
            "shared_scope": {"tables": ["higs"], "filters": []},
            "subplans": [_data_plan(), second],
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        }
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(_context())

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual("multi", result.plan_type)
        self.assertEqual(("p1",), result.validated_subplans[1].subplan.depends_on)


if __name__ == "__main__":
    unittest.main()
