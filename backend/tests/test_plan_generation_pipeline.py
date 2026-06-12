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

    def test_normalizes_legacy_field_names_before_validation(self):
        raw = {
            "plan_type": "single",
            "goal": "list target genes",
            "shared_scope": {},
            "subplans": [
                {
                    "subplan_id": "p1",
                    "question": "List target genes",
                    "dependency": "independent",
                    "depends_on": [],
                    "tool": "data.query_records",
                    "intent": "list",
                    "input": {
                        "task_type": "list",
                        "table": "higs",
                        "columns": ["Target Gene"],
                        "filters": [{"field": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}],
                        "group_by": [],
                        "aggregations": [],
                        "order_by": [],
                        "limit": 50,
                    },
                }
            ],
            "merge_plan": {},
        }
        ctx = _context()
        ctx.semantic_ir = type("IR", (), {"tables": ["higs"], "select": ["Target Gene"]})()
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(ctx)

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual(("higs",), result.accepted_plan.subplan.input.tables)
        self.assertEqual(("Target Gene",), result.accepted_plan.subplan.input.select)
        self.assertEqual("Target Pest", result.accepted_plan.subplan.input.filters[0].column)
        self.assertTrue(result.trace["normalization_applied"])
        self.assertTrue(result.trace["normalization_changes"])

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

    def test_normalizes_navigation_legacy_tables_to_routes(self):
        raw = _single_plan(
            {
                "subplan_id": "p1",
                "question": "Open the VIGS table.",
                "dependency": "independent",
                "depends_on": [],
                "tool": "ui.open_table",
                "intent": "navigate",
                "input": {"table_name": "vigs"},
            }
        )
        ctx = _context()
        ctx.decision = type("Decision", (), {"requires_sql": False})()
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(ctx)

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual(("vigs",), result.accepted_plan.subplan.input.routes)

    def test_normalizes_aggregate_legacy_shape(self):
        raw = _single_plan(
            {
                "subplan_id": "p1",
                "question": "How many SIGS records exist?",
                "dependency": "independent",
                "depends_on": [],
                "tool": "data.aggregate_records",
                "intent": "count",
                "input": {
                    "task_type": "count",
                    "table": "sigs",
                    "aggregation": {"function": "count", "column": "*"},
                    "filters": [{"field": "Target Pest", "operator": "EQ", "value": "Spodoptera exigua"}],
                },
            }
        )
        ctx = _context()
        ctx.route_prior = {"capability": "database_query", "requires_sql": True, "tables": ["sigs"]}
        ctx.trusted_constraints = {"tables": ["sigs"], "filters": []}
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(ctx)

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual(("sigs",), result.accepted_plan.subplan.input.tables)
        self.assertEqual(("*",), result.accepted_plan.subplan.input.select)
        self.assertEqual("=", result.accepted_plan.subplan.input.filters[0].operator)

    def test_allows_mixed_answer_subplan_under_sql_route_prior(self):
        answer = {
            "subplan_id": "p1",
            "question": "Explain HIGS",
            "dependency": "independent",
            "depends_on": [],
            "tool": "assistant.answer_concept",
            "intent": "explain",
            "input": {"task_type": "explain", "text": "Explain HIGS"},
        }
        raw = {
            "plan_type": "multi",
            "goal": "explain and list",
            "shared_scope": {},
            "subplans": [answer, _data_plan("p2")],
            "merge_plan": {},
        }
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(_context())

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual(["assistant.answer_concept", "data.query_records"], [item.subplan.tool for item in result.validated_subplans])

    def test_summarize_dependency_gets_reference_text(self):
        summary = {
            "subplan_id": "p2",
            "question": "Summarize",
            "dependency": "postprocess_dependent",
            "depends_on": ["p1"],
            "tool": "assistant.summarize_results",
            "intent": "summarize",
            "input": {},
        }
        raw = {
            "plan_type": "multi",
            "goal": "list and summarize",
            "shared_scope": {},
            "subplans": [_data_plan(), summary],
            "merge_plan": {},
        }
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: raw)

        result = pipeline.run(_context())

        self.assertTrue(result.success, result.contract_errors)
        self.assertEqual("explain", result.validated_subplans[1].subplan.intent)
        self.assertEqual("Summarize result from p1", result.validated_subplans[1].subplan.input.text)


if __name__ == "__main__":
    unittest.main()
