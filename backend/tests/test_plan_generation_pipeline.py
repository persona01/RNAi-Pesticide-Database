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
        self.assertEqual("llm_tool_plan_v1", ctx.plan_generation_trace["planner_source"])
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
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "limit": 1,
                },
                {
                    "id": "p2",
                    "question": "Count SIGS.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "count",
                    "tables": ["sigs"],
                    "filters": [],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "limit": 1,
                },
            ],
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(
            tables=[],
            filters=[],
            to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}},
        )
        ctx.semantic_ir = SimpleNamespace(
            shape="count",
            tables=["higs", "sigs"],
            constraints=[],
            select=[],
            group_by=[],
            aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
            order_by=[],
            compare_contract={},
        )

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("multi", result.plan_type)
        self.assertEqual(2, len(result.implemented_subplans))
        self.assertEqual("multi", ctx.plan_generation_trace["plan_type"])
        self.assertEqual(["p1", "p2"], ctx.plan_generation_trace["merge_plan"]["order"])

    def test_invalid_multi_with_one_subplan_is_rejected(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "multi",
            "goal": "count",
            "subplans": [
                {
                    "id": "p1",
                    "question": "Count SIGS.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "count",
                    "tables": ["sigs"],
                    "filters": [],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "limit": 1,
                },
            ],
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(tables=[], filters=[], to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}})

        result = pipeline.run(ctx, {})

        self.assertFalse(result.success)
        self.assertTrue(any(error.get("code") == "multi_subplan_count" for error in result.contract_errors))

    def test_single_compare_between_tables_stays_single_plan(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "single",
            "goal": "compare",
            "subplans": [
                {
                    "id": "p1",
                    "question": "Compare SIGS and HIGS records.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "compare",
                    "tables": ["sigs", "higs"],
                    "filters": [],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "limit": 50,
                },
            ],
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(tables=[], filters=[], to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}})
        ctx.semantic_ir = SimpleNamespace(
            shape="compare",
            tables=["sigs", "higs"],
            constraints=[],
            select=[],
            group_by=[],
            aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
            order_by=[],
            compare_contract={},
        )

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("single", result.plan_type)
        self.assertEqual(1, len(result.validated_subplans))

    def test_single_filter_conjunction_stays_single_plan(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "single",
            "goal": "list",
            "subplans": [
                {
                    "id": "p1",
                    "question": "List records for Spodoptera exigua and Target Gene CHS1.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "list",
                    "tables": ["sigs"],
                    "filters": [
                        {"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"},
                        {"column": "Target Gene", "operator": "=", "value": "CHS1"},
                    ],
                    "select": ["Target Pest", "Target Gene"],
                    "limit": 50,
                },
            ],
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(tables=[], filters=[], to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}})
        ctx.semantic_ir = SimpleNamespace(
            shape="list",
            tables=["sigs"],
            constraints=[],
            select=["Target Pest", "Target Gene"],
            group_by=[],
            aggregations=[],
            order_by=[],
            compare_contract={},
        )

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("single", result.plan_type)
        self.assertEqual(1, len(result.validated_subplans))

    def test_true_multi_task_is_returned_by_planner_contract(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "multi",
            "goal": "count",
            "subplans": [
                {
                    "id": "p1",
                    "question": "Count SIGS.",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "count",
                    "tables": ["sigs"],
                    "filters": [],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "limit": 1,
                },
                {
                    "id": "p2",
                    "question": "List top target genes.",
                    "dependency": "shared_scope",
                    "tool": "sql_query",
                    "task_type": "rank",
                    "tables": ["sigs"],
                    "filters": [],
                    "group_by": ["Target Gene"],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "order_by": [{"column": "count", "direction": "DESC"}],
                    "limit": 5,
                },
            ],
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(tables=[], filters=[], to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}})
        ctx.semantic_ir = SimpleNamespace(
            shape="",
            tables=["sigs"],
            constraints=[],
            select=[],
            group_by=[],
            aggregations=[],
            order_by=[],
            compare_contract={},
        )

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("multi", result.plan_type)
        self.assertEqual(2, len(result.validated_subplans))

    def test_mixed_chinese_multi_task_is_returned_by_planner_contract(self):
        pipeline = PlanGenerationPipeline(llm_adapter=lambda _payload: {
            "plan_type": "multi",
            "goal": "list",
            "subplans": [
                {
                    "id": "p1",
                    "question": "列出小菜蛾High靶基因",
                    "dependency": "independent",
                    "tool": "sql_query",
                    "task_type": "list",
                    "tables": ["sigs"],
                    "filters": [{"column": "Knockdown Efficiency", "operator": "=", "value": "High"}],
                    "select": ["Target Gene", "Knockdown Efficiency"],
                    "limit": 50,
                },
                {
                    "id": "p2",
                    "question": "说明如何下载结果",
                    "dependency": "postprocess_dependent",
                    "depends_on": ["p1"],
                    "tool": "assistant.summarize_results",
                    "task_type": "explain",
                    "tables": [],
                },
            ],
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        })
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(tables=[], filters=[], to_metadata=lambda: {"tables": [], "filters": [], "compare_contract": {}})
        ctx.semantic_ir = SimpleNamespace(
            shape="",
            tables=["sigs"],
            constraints=[],
            select=[],
            group_by=[],
            aggregations=[],
            order_by=[],
            compare_contract={},
        )

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("multi", result.plan_type)
        self.assertEqual(2, len(result.validated_subplans))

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

    def test_missing_trusted_filter_regenerates_without_backend_merge(self):
        calls = []

        def llm_adapter(payload):
            calls.append(payload)
            if len(calls) == 1:
                return {
                    "sql_plan": {
                        "tool": "sql_query",
                        "task_type": "list",
                        "tables": ["higs"],
                        "filters": [],
                        "select": ["Target Gene"],
                        "limit": 50,
                    }
                }
            return {
                "sql_plan": {
                    "tool": "sql_query",
                    "task_type": "list",
                    "tables": ["higs"],
                    "filters": [{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
                    "select": ["Target Gene"],
                    "limit": 50,
                }
            }

        pipeline = SingleTaskPlanPipeline(llm_adapter=llm_adapter)
        ctx = self._ctx()
        ctx.bound = SimpleNamespace(
            tables=["higs"],
            filters=[{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
            to_metadata=lambda: {
                "tables": ["higs"],
                "filters": [{"column": "Target Gene", "operator": "=", "value": "CHS1"}],
                "compare_contract": {},
            },
        )

        result = pipeline.run(ctx, {"table_hints": ["higs"]})

        self.assertTrue(result.success)
        self.assertEqual(2, len(calls))
        self.assertIn("missing_report", calls[1])
        self.assertEqual([{"column": "Target Gene", "operator": "=", "value": "CHS1"}], ctx.validated_plan["filters"])
        self.assertTrue(ctx.plan_generation_trace["regeneration_attempted"])
        self.assertEqual(1.0, ctx.plan_generation_trace["bounded_slot_coverage"]["coverage_rate"])

    def test_new_tool_schema_plan_is_accepted(self):
        pipeline = SingleTaskPlanPipeline(llm_adapter=lambda _payload: {
            "plan_type": "single",
            "goal": "list",
            "subplans": [
                {
                    "id": "p1",
                    "tool": "data.query_records",
                    "intent": "list",
                    "dependency": "independent",
                    "depends_on": [],
                    "input": {
                        "tables": ["higs"],
                        "filters": [],
                        "select": ["Target Gene"],
                        "limit": 50,
                    },
                    "evidence_refs": ["semantic_ir.tables[0]"],
                }
            ],
        })
        ctx = self._ctx()

        result = pipeline.run(ctx, {})

        self.assertTrue(result.success)
        self.assertEqual("data.query_records", ctx.validated_plan["tool"])
        self.assertEqual(["higs"], ctx.validated_plan["tables"])


if __name__ == "__main__":
    unittest.main()
