from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import api.ai_routes as ai_routes  # noqa: E402
from api.ai_routes import _failed_event_from_response  # noqa: E402
from services import ai_service  # noqa: E402
from services.contracts import ErrorResponse  # noqa: E402
from services.hybrid_retriever import IntentRoute  # noqa: E402
from runtime_env import get_plan_graph_max_workers  # noqa: E402
from scripts.run_ai_assistant_stress_v14 import run_sse_case  # noqa: E402
from scripts.run_ai_assistant_stress_v14 import _append_checkpoint, _checkpoint_path, _load_checkpoint  # noqa: E402
from scripts.run_ai_assistant_stress_v14 import run_performance, summarize, _failure_category  # noqa: E402


class AiServiceObservabilityTests(unittest.TestCase):
    def test_concept_answer_short_circuits_before_planning(self):
        retriever = Mock()
        retriever.extract_hints.return_value = {}
        retriever.retrieve.return_value = {"contexts": ["concept"]}
        decision = SimpleNamespace(capability="concept_answer", requires_sql=False, tables=[], reason="concept")

        with (
            patch("services.ai_service.call_answer_llm", return_value="concept answer") as answer_llm,
            patch("services.ai_service._run_request_planning") as planning,
            patch("services.ai_service._execute_single_task_stream") as single_task,
            patch("services.ai_service._execute_planned_multi_task") as multi_task,
        ):
            events = list(
                ai_service._answer_non_database_stream(
                    "What is VIGS?",
                    decision,
                    retriever,
                    {},
                    "req-1",
                    ai_service._new_timings(),
                )
            )

        response = events[-1]["data"]
        self.assertEqual("answer", response.kind)
        self.assertEqual("concept_answer", response.metadata["capability"])
        self.assertEqual("assistant.answer_concept", response.metadata["tool"])
        self.assertEqual(IntentRoute.ANSWER, retriever.retrieve.call_args.args[1])
        answer_llm.assert_called_once()
        planning.assert_not_called()
        single_task.assert_not_called()
        multi_task.assert_not_called()

    def test_product_help_still_injects_help_reference(self):
        retriever = Mock()
        retriever.extract_hints.return_value = {}
        retriever.retrieve.return_value = {"contexts": ["help"]}
        retriever.route_intent.return_value = (IntentRoute.HELP,)
        decision = SimpleNamespace(capability="product_help", requires_sql=False, tables=[], reason="help")

        with patch("services.ai_service.load_help_reference", return_value="help docs") as help_docs:
            events = list(
                ai_service._answer_non_database_stream(
                    "How do I download data?",
                    decision,
                    retriever,
                    {},
                    "req-help",
                    ai_service._new_timings(),
                )
            )

        response = events[-1]["data"]
        self.assertEqual("answer", response.kind)
        self.assertEqual("product_help", response.metadata["capability"])
        self.assertEqual("assistant.answer_concept", response.metadata["tool"])
        self.assertEqual(IntentRoute.HELP, retriever.retrieve.call_args.args[1])
        self.assertEqual("help docs", retriever.retrieve.return_value["help_reference"])
        help_docs.assert_called_once()

    def test_concept_answer_helper_uses_answer_intent(self):
        retriever = Mock()
        retriever.extract_hints.return_value = {}
        retriever.retrieve.return_value = {"contexts": ["concept"]}
        decision = SimpleNamespace(capability="concept_answer", requires_sql=False, tables=[], reason="concept")

        with patch("services.ai_service.call_answer_llm", return_value="concept answer"):
            events = list(
                ai_service._answer_non_database_stream(
                    "What is VIGS?",
                    decision,
                    retriever,
                    {},
                    "req-concept",
                    ai_service._new_timings(),
                )
            )

        response = events[-1]["data"]
        self.assertEqual(IntentRoute.ANSWER, retriever.retrieve.call_args.args[1])
        self.assertEqual("concept_answer", response.metadata["capability"])

    def test_semantic_lookup_schema_route_short_circuits_to_schema_stream(self):
        retriever = Mock()
        retriever.extract_hints.return_value = {}
        retriever.retrieve.return_value = {"contexts": ["schema"]}
        executor = Mock()
        executor.execute.return_value = SimpleNamespace(row_count=0)
        response = Mock()
        response.metadata = {}
        response.markdown = "schema answer"
        response.content = "schema answer"
        response.model_copy.return_value = response
        synthesizer = Mock()
        synthesizer.synthesize.return_value = response
        result_normalizer = Mock()
        decision = SimpleNamespace(capability="database_query", requires_sql=True, tables=["higs"], reason="db")
        semantic_ir = SimpleNamespace(
            route="lookup_schema",
            capability="database_query",
            requires_sql=True,
            tables=["higs"],
            output_mode="table",
            diagnostics={},
        )

        with (
            patch("services.ai_service._capability_router.decide", return_value=decision),
            patch("services.ai_service._analytic_intent_resolver.resolve", return_value=semantic_ir),
            patch("services.ai_service._components", return_value=(retriever, executor, synthesizer, result_normalizer, Mock(), Mock(), Mock(), Mock())),
        ):
            events = list(
                ai_service._execute_single_task_stream(
                    "Which columns can I query in the higs table?",
                    "session-1",
                    retriever,
                    executor,
                    synthesizer,
                    result_normalizer,
                    timings=ai_service._new_timings(),
                    request_id="req-schema",
                )
            )

        self.assertTrue(any(event.get("type") == "tool" and event.get("tool") == "data.lookup_schema" for event in events))
        synthesizer.synthesize.assert_called_once()
        executor.execute.assert_called_once()

    def test_planner_failure_metadata_is_preserved_in_trace(self):
        ctx = SimpleNamespace(
            request_id="req-1",
            query="List target genes",
            llm_plan_errors=[],
            llm_plan="placeholder",
            validated_plan="placeholder",
            validation_errors=[],
            plan_generation_trace={"regeneration_attempted": True, "guard_results": [{"subplan_id": "p1", "status": "reject"}]},
        )
        result = SimpleNamespace(
            success=False,
            failure_reason="contract_error",
            planner_source="llm_tool_plan_v2",
            contract_errors=[{"code": "missing_trusted_filter", "path": "subplans[0].input.filters"}],
        )

        with patch("services.ai_service._plan_generation_pipeline", Mock(run=Mock(return_value=result))):
            ai_service._run_request_planning(ctx, {}, ai_service._new_timings())

        self.assertEqual(["llm_tool_plan_failed:contract_error"], ctx.llm_plan_errors)
        self.assertEqual("contract_error", ctx.plan_generation_trace["failure_reason"])
        self.assertEqual("llm_tool_plan_v2", ctx.plan_generation_trace["planner_source"])
        self.assertEqual([{"code": "missing_trusted_filter", "path": "subplans[0].input.filters"}], ctx.plan_generation_trace["contract_errors"])
        self.assertTrue(ctx.plan_generation_trace["regeneration_attempted"])
        self.assertEqual([{"subplan_id": "p1", "status": "reject"}], ctx.plan_generation_trace["guard_results"])
        self.assertEqual([{"code": "missing_trusted_filter", "path": "subplans[0].input.filters"}], ctx.validation_errors)

    def test_failed_sse_event_keeps_metadata_details(self):
        response = ErrorResponse(
            contract_version="2.0",
            request_id="req-2",
            code="VALIDATION_ERROR",
            message="Planner failed",
            retryable=False,
            metadata={
                "reason": "Planner produced no valid plan.",
                "failure_reason": "missing_trusted_filter",
                "validation_errors": [{"code": "missing_trusted_filter"}],
                "plan_generation": {"contract_errors": [{"code": "missing_trusted_filter"}]},
            },
        )

        event = _failed_event_from_response("req-2", 7, response)

        self.assertEqual({"code": "missing_trusted_filter"}, event.payload.details["validation_errors"][0])
        self.assertEqual([{"code": "missing_trusted_filter"}], event.payload.details["plan_generation"]["contract_errors"])

    def test_runner_reads_failure_details_from_failed_sse_event(self):
        case = {
            "id": "V14-001",
            "question": "What is VIGS?",
            "turns": ["What is VIGS?"],
            "expected": {"tools": []},
        }

        def _fake_stream(*_args, **_kwargs):
            yield {
                "event": "failed",
                "request_id": "req-3",
                "payload": {
                    "code": "VALIDATION_ERROR",
                    "message": "Planner failed",
                    "retryable": False,
                    "details": {
                        "failure_reason": "missing_trusted_filter",
                        "plan_generation": {
                            "contract_errors": [{"code": "missing_trusted_filter"}],
                            "planner_source": "llm_tool_plan_v2",
                        },
                    },
                },
            }

        with patch("scripts.run_ai_assistant_stress_v14.stream_ai_chat_events", side_effect=_fake_stream):
            result = run_sse_case(case, "http://127.0.0.1:9000", 1.0)

        self.assertEqual("missing_trusted_filter", result["failure_reason"])
        self.assertEqual([{"code": "missing_trusted_filter"}], result["contract_errors"])
        self.assertEqual("llm_tool_plan_v2", result["plan_generation"]["planner_source"])

    def test_runner_rejects_data_result_without_expected_filter_observability(self):
        case = {
            "id": "V14-017",
            "question": "List records for Myzus persicae.",
            "turns": ["List records for Myzus persicae."],
            "expected": {
                "tools": ["data.query_records"],
                "filters": [{"column": "Target Pest", "operator": "=", "value": "Myzus persicae"}],
            },
        }

        def _fake_stream(*_args, **_kwargs):
            yield {
                "event": "complete",
                "request_id": "req-17",
                "payload": {
                    "kind": "data_result",
                    "tool": "data.query_records",
                    "metadata": {"empty_result_recovery": "explicit_empty_result"},
                },
            }

        with patch("scripts.run_ai_assistant_stress_v14.stream_ai_chat_events", side_effect=_fake_stream):
            result = run_sse_case(case, "http://127.0.0.1:9000", 1.0)

        self.assertFalse(result["ok"])
        self.assertEqual("accuracy_failure", result["failure_category"])
        self.assertIn("unexpected_empty_result_recovery", result["expectation_failures"])
        self.assertIn("missing_plan_generation", result["expectation_failures"])
        self.assertIn("missing_expected_filters", result["expectation_failures"])

    def test_runner_accepts_data_result_with_expected_filter_in_plan_generation(self):
        case = {
            "id": "V14-017",
            "question": "List records for Myzus persicae.",
            "turns": ["List records for Myzus persicae."],
            "expected": {
                "tools": ["data.query_records"],
                "filters": [{"column": "Target Pest", "operator": "=", "value": "Myzus persicae"}],
            },
        }

        def _fake_stream(*_args, **_kwargs):
            yield {
                "event": "complete",
                "request_id": "req-17",
                "payload": {
                    "kind": "data_result",
                    "tool": "data.query_records",
                    "metadata": {
                        "plan_generation": {
                            "planner_source": "llm_tool_plan_v2",
                            "validated_subplans": [
                                {
                                    "subplan": {
                                        "tool": "data.query_records",
                                        "input": {
                                            "filters": [
                                                {"column": "Target Pest", "operator": "=", "value": "Myzus persicae"}
                                            ]
                                        },
                                    }
                                }
                            ],
                        }
                    },
                },
            }

        with patch("scripts.run_ai_assistant_stress_v14.stream_ai_chat_events", side_effect=_fake_stream):
            result = run_sse_case(case, "http://127.0.0.1:9000", 1.0)

        self.assertTrue(result["ok"])
        self.assertEqual([], result["expectation_failures"])
        self.assertEqual([{"column": "Target Pest", "operator": "=", "value": "Myzus persicae"}], result["actual_filters"])

    def test_failure_category_groups_capacity_and_validation(self):
        self.assertEqual(
            "passed",
            _failure_category({
                "error": "",
                "stream_error": "",
                "final_response_seen": True,
                "ok": True,
            }),
        )
        self.assertEqual(
            "capacity_failure",
            _failure_category({
                "error": "QUEUE_TIMEOUT",
                "stream_error": "Assistant request queue timed out.",
                "final_response_seen": False,
                "ok": False,
            }),
        )
        self.assertEqual(
            "planner_validation_failure",
            _failure_category({
                "error": "VALIDATION_ERROR",
                "stream_error": "Planner failed",
                "final_response_seen": True,
                "ok": False,
                "plan_generation": {"contract_errors": [{"code": "missing_trusted_filter"}]},
            }),
        )

    def test_summary_ignores_passed_cases_in_failure_buckets(self):
        summary = summarize(
            [
                {
                    "ok": True,
                    "elapsed_ms": 10.0,
                    "final_response_seen": True,
                    "failure_category": "accuracy_failure",
                },
                {
                    "ok": False,
                    "elapsed_ms": 20.0,
                    "final_response_seen": True,
                    "failure_category": "planner_validation_failure",
                },
            ]
        )

        self.assertEqual(1, summary["passed"])
        self.assertEqual(1, summary["failed"])
        self.assertEqual({"planner_validation_failure": 1}, summary["failure_categories"])

    def test_checkpoint_writes_and_loads_incrementally(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            checkpoint = _checkpoint_path(output)
            self.assertIsNotNone(checkpoint)
            result = {"id": "V14-001", "ok": True, "elapsed_ms": 1.0}
            _append_checkpoint(checkpoint, result)
            self.assertEqual([result], _load_checkpoint(checkpoint))
            self.assertTrue(checkpoint.exists())

    def test_test_runner_header_requires_enabled_runtime(self):
        with patch.object(ai_routes, "request", SimpleNamespace(headers={"X-Assistant-Test-Run": "v14"})):
            with patch.object(ai_routes, "test_runner_enabled", return_value=True):
                self.assertTrue(ai_routes._is_test_runner_request())
            with patch.object(ai_routes, "test_runner_enabled", return_value=False):
                self.assertFalse(ai_routes._is_test_runner_request())
        with patch.object(ai_routes, "request", SimpleNamespace(headers={})):
            self.assertFalse(ai_routes._is_test_runner_request())

    def test_plan_graph_workers_default_is_raised(self):
        with patch("os.getenv", return_value=""):
            self.assertEqual(2, get_plan_graph_max_workers())

    def test_performance_repeats_skip_completed_run_keys(self):
        case = {
            "id": "V14-200",
            "entry": "full_pipeline",
            "question": "List target genes",
            "expected": {"tools": []},
            "performance": {"repetitions": 2, "concurrency": 2},
        }

        with patch("scripts.run_ai_assistant_stress_v14.run_sse_case", return_value={"id": "V14-200", "run_key": "V14-200#perf#2", "ok": True}) as run_case:
            results = run_performance([case], "http://localhost:5000", 1.0, 2, 2, completed_keys={"V14-200#perf#1"})

        self.assertEqual(1, run_case.call_count)
        self.assertEqual("V14-200#perf#2", results[0]["run_key"])


if __name__ == "__main__":
    unittest.main()
