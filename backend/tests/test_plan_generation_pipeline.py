from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.pipeline_context import PipelineContext  # noqa: E402
from services.plan_generation_pipeline import PlanGenerationPipeline, SingleTaskPlanPipeline  # noqa: E402


class PlanGenerationPipelineTests(unittest.TestCase):
    def _ctx(self, *, requires_sql: bool = True) -> PipelineContext:
        ctx = PipelineContext(query="List HIGS records.")
        ctx.decision = SimpleNamespace(
            capability="database_query" if requires_sql else "concept_answer",
            requires_sql=requires_sql,
            reason="fixture",
            tables=["higs"],
        )
        ctx.route_prior = {
            "capability": ctx.decision.capability,
            "requires_sql": requires_sql,
            "tables": ["higs"],
        }
        ctx.bound = SimpleNamespace(
            tables=["higs"],
            filters=[],
            to_metadata=lambda: {"tables": ["higs"], "filters": [], "compare_contract": {}},
        )
        ctx.semantic_ir = SimpleNamespace(
            shape="list",
            tables=["higs"],
            constraints=[],
            select=["Target Gene"],
            group_by=[],
            aggregations=[],
            order_by=[],
            compare_contract={},
        )
        return ctx

    def test_sql_plan_is_implemented_to_validated_plan(self):
        pipeline = SingleTaskPlanPipeline(llm_adapter=lambda _payload: {
            "sql_plan": {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["higs"],
                "filters": [],
                "select": ["Target Gene"],
                "group_by": [],
                "aggregations": [],
                "order_by": [],
                "limit": 10,
            }
        })
        ctx = self._ctx()

        result = pipeline.run(ctx, {"table_hints": ["higs"]})

        self.assertTrue(result.success)
        self.assertEqual("prototype_v1", ctx.plan_generation_trace["planner_source"])
        self.assertEqual("sql_query", ctx.validated_plan["tool"])
        self.assertEqual(["Target Gene"], ctx.validated_plan["select"])

    def test_non_sql_answer_does_not_enter_sql_builder(self):
        pipeline = SingleTaskPlanPipeline(llm_adapter=lambda _payload: {
            "sql_plan": {"tool": "answer", "task_type": "explain", "text": "RNAi explanation."}
        })
        ctx = self._ctx(requires_sql=False)

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("answer", ctx.validated_plan["tool"])
        self.assertEqual("explain", ctx.validated_plan["task_type"])

    def test_route_mismatch_fails_for_sql_required_route(self):
        pipeline = SingleTaskPlanPipeline(llm_adapter=lambda _payload: {
            "sql_plan": {"tool": "answer", "task_type": "explain", "text": "Not SQL."}
        })
        ctx = self._ctx(requires_sql=True)

        result = pipeline.run(ctx, {})

        self.assertFalse(result.success)
        self.assertEqual("route_prior_tool_mismatch", result.failure_reason)
        self.assertIsNone(ctx.validated_plan)

    def test_sql_compile_failure_is_contract_failure(self):
        class FailingSqlBuilder:
            def build(self, _plan):
                raise ValueError("compile failed")

        pipeline = SingleTaskPlanPipeline(llm_adapter=lambda _payload: {
            "sql_plan": {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["higs"],
                "filters": [],
                "select": ["Target Gene"],
                "group_by": [],
                "aggregations": [],
                "order_by": [],
                "limit": 10,
            }
        }, sql_builder=FailingSqlBuilder())
        ctx = self._ctx()

        result = pipeline.run(ctx, {})

        self.assertFalse(result.success)
        self.assertEqual("sql_compile_failure", result.failure_reason)
        self.assertIsNone(ctx.validated_plan)

    def test_multi_plan_contract_is_implemented_as_subplans(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "multi",
            "goal": "compare",
            "subplans": [
                {
                    "id": "p1",
                    "question": "Count HIGS.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "count",
                    "tables": ["higs"],
                    "filters": [],
                },
                {
                    "id": "p2",
                    "question": "Count SIGS.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "count",
                    "tables": ["sigs"],
                    "filters": [],
                },
            ],
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        })
        ctx = self._ctx()

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("multi", result.plan_type)
        self.assertEqual(2, len(result.implemented_subplans))
        self.assertEqual("multi", ctx.plan_generation_trace["plan_type"])
        self.assertEqual(["p1", "p2"], ctx.plan_generation_trace["merge_plan"]["order"])

    def test_invalid_dependency_id_is_rejected(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "multi",
            "goal": "compare",
            "subplans": [
                {"id": "p1", "dependency": "independent", "tool": "sql_query", "task_type": "count", "tables": ["higs"]},
                {"id": "p2", "dependency": "result_dependent", "depends_on": ["missing"], "tool": "sql_query", "task_type": "count", "tables": ["higs"]},
            ],
        })
        ctx = self._ctx()

        result = pipeline.run(ctx, {})

        self.assertFalse(result.success)
        self.assertEqual("contract_error", result.failure_reason)
        self.assertTrue(any(error.get("code") == "invalid_dependency_id" for error in result.contract_errors))

    def test_postprocess_dependent_subplan_does_not_compile_sql(self):
        class FailingSqlBuilder:
            def build(self, _plan):
                raise AssertionError("postprocess subplans must not compile SQL")

        pipeline = PlanGenerationPipeline(
            llm_adapter=lambda _payload: {
                "plan_type": "single",
                "goal": "explain",
                "subplans": [
                    {
                        "id": "p1",
                        "dependency": "postprocess_dependent",
                        "tool": "sql_query",
                        "task_type": "explain",
                        "tables": [],
                    }
                ],
            },
            sql_builder=FailingSqlBuilder(),
        )
        ctx = self._ctx(requires_sql=False)

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("postprocess_dependent", result.implemented_plan["dependency"])


if __name__ == "__main__":
    unittest.main()
