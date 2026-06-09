from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services import ai_service  # noqa: E402
from services.tool_executor import ToolResult  # noqa: E402




def _collect_stream_result(*args, **kwargs):
    """Collect the final result from _execute_single_task_stream."""
    result = None
    for event in ai_service._execute_single_task_stream(*args, **kwargs):
        if event.get("type") == "result":
            result = event.get("data")
    return result

class FakeRetriever:
    def extract_hints(self, _query):
        return {"table_hints": ["higs"], "schema_matches": [], "entity_hints": {}}

    def retrieve(self, *_args, **_kwargs):
        return {}


class FakeExecutor:
    def execute(self, plan):
        return ToolResult(
            tool=plan.get("tool", "sql_query"),
            columns=["Target Gene"],
            rows=[{"Target Gene": "SNF7"}],
            extra={"generated_sql": "select target_gene from higs"},
        )


class FakeSynthesizer:
    def synthesize(self, plan, tool_result, _query, conversation_history=None):
        return {
            "intent": "chat_qa",
            "mode": "sql_result",
            "content": "ok",
            "markdown": "ok",
            "sources": [],
            "metadata": {"answer_mode": "sql_result", "row_count": tool_result.row_count},
        }

    def synthesize_multi(self, multi_result, conversation_history=None):
        return {
            "intent": "answer",
            "mode": "answer",
            "content": "multi ok",
            "markdown": "multi ok",
            "sources": [],
            "metadata": {
                "answer_mode": "multi_sql_result",
                "multi_task": True,
                "subtask_count": multi_result.get("subtask_count", 0),
                "success_count": multi_result.get("success_count", 0),
                "failed_count": multi_result.get("failed_count", 0),
            },
        }


class FakeSkeleton:
    def merge_llm_plan(self, plan):
        return dict(plan)


class FakeSkeletonBuilder:
    def build(self, *_args, **_kwargs):
        return FakeSkeleton()


class FakePrototypePipeline:
    def __init__(self, *, success=True):
        self.success = success

    def run(self, ctx, _hints):
        if not self.success:
            ctx.plan_generation_trace = {"planner_source": "prototype_v1", "failure_reason": "contract_error"}
            return SimpleNamespace(success=False, failure_reason="contract_error")
        plan = {
            "tool": "sql_query",
            "task_type": "list",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
            "limit": 50,
        }
        ctx.llm_plan = dict(plan)
        ctx.validated_plan = dict(plan)
        ctx.plan_generation_trace = {
            "planner_source": "prototype_v1",
            "recovery_source": "raw_plan",
            "implemented_plan": dict(plan),
        }
        return SimpleNamespace(success=True, failure_reason="")


class FakeUnifiedMultiPipeline:
    def run(self, ctx, _hints):
        plans = [
            {
                "id": "p1",
                "question": "first",
                "dependency": "independent",
                "tool": "sql_query",
                "task_type": "count",
                "tables": ["higs"],
                "filters": [],
                "select": [],
                "group_by": [],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                "order_by": [],
                "limit": 1,
                "metadata": {},
            },
            {
                "id": "p2",
                "question": "second",
                "dependency": "independent",
                "tool": "sql_query",
                "task_type": "count",
                "tables": ["higs"],
                "filters": [],
                "select": [],
                "group_by": [],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                "order_by": [],
                "limit": 1,
                "metadata": {},
            },
        ]
        ctx.llm_plan = dict(plans[0])
        ctx.validated_plan = dict(plans[0])
        ctx.plan_generation_trace = {
            "planner_source": "prototype_v1",
            "plan_type": "multi",
            "subplans": plans,
            "implemented_subplans": plans,
            "merge_plan": {"mode": "sections", "order": ["p1", "p2"]},
        }
        return SimpleNamespace(success=True, plan_type="multi", implemented_subplans=plans, failure_reason="")


class FakeLegacyPlanGenerator:
    def generate(self, ctx):
        ctx.llm_plan = {
            "tool": "sql_query",
            "task_type": "list",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
            "limit": 50,
        }


class FakeSlotValidator:
    def validate_and_fix(self, ctx):
        ctx.validated_plan = dict(ctx.llm_plan)


class AiSingleTaskPlanPipelineTests(unittest.TestCase):
    def _patch_common(self, pipeline):
        decision = SimpleNamespace(
            capability="database_query",
            requires_sql=True,
            reason="fixture",
            tables=["higs"],
        )
        bound = SimpleNamespace(
            tables=["higs"],
            filters=[],
            trusted_species=[],
            to_metadata=lambda: {"tables": ["higs"], "filters": [], "compare_contract": {}},
        )
        return [
            patch.object(ai_service, "_single_task_plan_pipeline", pipeline),
            patch.object(ai_service._capability_router, "decide", return_value=decision),
            patch.object(ai_service._capability_router, "route", return_value="database_query"),
            patch.object(ai_service._slot_binder, "bind", return_value=bound),
            patch.object(ai_service._analytic_intent_resolver, "resolve", return_value=SimpleNamespace(shape="list", tables=["higs"])),
            patch.object(ai_service, "_gene_extractor", SimpleNamespace(extract=lambda _ctx: None)),
            patch.object(ai_service, "_empty_recovery", SimpleNamespace(recover=lambda _ctx: False)),
            patch.object(ai_service, "_cross_validator", SimpleNamespace(validate=lambda _ctx: None)),
            patch.object(ai_service, "_slot_validator", FakeSlotValidator()),
            patch.object(ai_service, "_llm_plan_gen", FakeLegacyPlanGenerator()),
        ]

    def test_execute_single_task_uses_prototype_pipeline(self):
        patches = self._patch_common(FakePrototypePipeline(success=True))
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9]:
            response = _collect_stream_result(
                query="List HIGS records.",
                session_key="test",
                retriever=FakeRetriever(),
                validator=SimpleNamespace(),
                executor=FakeExecutor(),
                synthesizer=FakeSynthesizer(),
                skeleton_builder=FakeSkeletonBuilder(),
                timings=ai_service._new_timings(),
            )

        trace = response["metadata"]["pipeline_trace"]
        self.assertEqual("prototype_v1", trace["plan_generation"]["planner_source"])
        self.assertEqual("raw_plan", trace["plan_generation"]["recovery_source"])
        self.assertEqual("sql_query", response["metadata"]["plan_summary"]["tool"])

    def test_execute_single_task_falls_back_to_legacy_on_prototype_failure(self):
        patches = self._patch_common(FakePrototypePipeline(success=False))
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9]:
            response = _collect_stream_result(
                query="List HIGS records.",
                session_key="test",
                retriever=FakeRetriever(),
                validator=SimpleNamespace(),
                executor=FakeExecutor(),
                synthesizer=FakeSynthesizer(),
                skeleton_builder=FakeSkeletonBuilder(),
                timings=ai_service._new_timings(),
            )

        trace = response["metadata"]["pipeline_trace"]
        self.assertEqual("legacy_fallback", trace["plan_generation"]["planner_source"])
        self.assertEqual("contract_error", trace["plan_generation"]["new_planner_failure_reason"])
        self.assertEqual("sql_query", response["metadata"]["plan_summary"]["tool"])

    def test_unified_multi_task_preserves_response_contract(self):
        patches = self._patch_common(FakeUnifiedMultiPipeline())
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8], patches[9]:
            response = ai_service._execute_unified_multi_task(
                query="Show first and second.",
                sub_questions=[SimpleNamespace(text="first"), SimpleNamespace(text="second")],
                session_key="test",
                retriever=FakeRetriever(),
                executor=FakeExecutor(),
                synthesizer=FakeSynthesizer(),
                result_normalizer=ai_service.ResultNormalizer(),
                timings=ai_service._new_timings(),
            )

        self.assertIsNotNone(response)
        self.assertTrue(response["metadata"]["multi_task"])
        self.assertEqual(2, response["metadata"]["subtask_count"])
        self.assertEqual(2, response["metadata"]["success_count"])
        trace = response["metadata"]["pipeline_trace"]
        self.assertEqual("multi", trace["plan_generation"]["plan_type"])
        self.assertEqual("plan_graph_executor", trace["plan_generation"]["executor_source"])


if __name__ == "__main__":
    unittest.main()
