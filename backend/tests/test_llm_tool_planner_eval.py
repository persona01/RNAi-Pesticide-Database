from __future__ import annotations

import json
import sys
import unittest
from unittest import mock
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from scripts.prototypes.llm_tool_planner_eval import (  # noqa: E402
    DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL,
    DEFAULT_CASES_PATH_V13_5,
    PlanGuard,
    PlanVocabularyNormalizer,
    PlanContractValidator,
    RepairGate,
    ToolImpactAblationRunner,
    ToolImpactConfig,
    _aggregate_repeat_results,
    _extract_sql_plan,
    _select_configs,
    _load_cases,
    _should_repair,
    live_llm_adapter,
    score_plan,
)
from runtime_env import get_llm_runtime_settings  # noqa: E402


class LlmToolPlannerEvalTests(unittest.TestCase):
    def test_llm_runtime_settings_ignores_cached_config_import_order(self):
        import config
        import os
        import runtime_env

        config.DEEPSEEK_API_KEY = ""

        def fake_load_backend_env():
            os.environ["DEEPSEEK_API_KEY"] = "sk-import-order"
            os.environ["DEEPSEEK_API_BASE"] = "https://example.test"
            os.environ["DEEPSEEK_MODEL"] = "deepseek-test"

        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(runtime_env, "load_backend_env", fake_load_backend_env):
                settings = get_llm_runtime_settings()

        self.assertEqual("sk-import-order", settings["api_key"])
        self.assertTrue(settings["api_key_present"])
        self.assertEqual("https://example.test/v1", settings["base_url"])
        self.assertEqual("deepseek-test", settings["model"])

    def test_live_adapter_reports_missing_api_key_without_network(self):
        import os
        import runtime_env

        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(runtime_env, "load_backend_env", lambda: None):
                result = live_llm_adapter({"id": "missing", "question": "List HIGS."}, ToolImpactConfig("llm_only"), {})

        self.assertEqual("api_key_missing", result["error"])
        self.assertEqual({}, result["sql_plan"])

    def test_live_adapter_uses_runtime_settings_and_extracts_sql_plan(self):
        import os
        import runtime_env

        captured: dict[str, object] = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps({
                                    "goal": "list",
                                    "sql_plan": {
                                        "tool": "sql_query",
                                        "task_type": "list",
                                        "tables": ["higs"],
                                        "filters": [],
                                        "select": ["Target Gene"],
                                        "group_by": [],
                                        "aggregations": [],
                                        "order_by": [],
                                        "limit": 50,
                                    },
                                    "confidence": 1.0,
                                })
                            }
                        }
                    ]
                }

        def fake_load_backend_env():
            os.environ["DEEPSEEK_API_KEY"] = "sk-live"
            os.environ["DEEPSEEK_API_BASE"] = "https://llm.test"
            os.environ["DEEPSEEK_MODEL"] = "deepseek-live"

        def fake_post_chat_completions(*, base_url, api_key, payload, timeout):
            captured.update({"base_url": base_url, "api_key": api_key, "payload": payload, "timeout": timeout})
            return FakeResponse()

        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(runtime_env, "load_backend_env", fake_load_backend_env):
                with mock.patch("services.deepseek_http_client.post_chat_completions", fake_post_chat_completions):
                    result = live_llm_adapter({"id": "live", "question": "List HIGS."}, ToolImpactConfig("llm_only"), {})

        self.assertEqual("https://llm.test/v1", captured["base_url"])
        self.assertEqual("sk-live", captured["api_key"])
        self.assertEqual("deepseek-live", captured["payload"]["model"])
        self.assertEqual({"type": "json_object"}, captured["payload"]["response_format"])
        self.assertEqual("sql_query", _extract_sql_plan(result)["tool"])

    def test_normalizer_maps_external_tool_vocabulary(self):
        case = {
            "expected_tool": "query_database",
            "expected_shape": "ranking",
        }
        plan = {
            "tool": "compose_rank_plan",
            "task_type": "top",
        }

        normalized_case = PlanVocabularyNormalizer.case(case)
        normalized_plan = PlanVocabularyNormalizer.plan(plan)

        self.assertEqual("sql_query", normalized_case["expected_tool"])
        self.assertEqual("rank", normalized_case["expected_shape"])
        self.assertEqual("sql_query", normalized_plan["tool"])
        self.assertEqual("rank", normalized_plan["task_type"])
        self.assertEqual("explain", PlanVocabularyNormalizer.task_type("instruction"))

    def test_score_uses_normalized_case_and_plan_vocabulary(self):
        case = {
            "expected_tool": "query_database",
            "expected_shape": "list",
            "expected_tables": ["higs"],
        }
        plan = {
            "tool": "database_query",
            "task_type": "list",
            "tables": ["higs"],
            "filters": [],
            "select": [],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
        }

        score = score_plan(case, plan)

        self.assertEqual(1.0, score["parts"]["tool"])

    def test_rank_plan_scores_required_fields(self):
        case = {
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }
        plan = {
            "tool": "sql_query",
            "task_type": "rank",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": ["Target Gene"],
            "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
            "order_by": [{"column": "count", "direction": "DESC"}],
            "limit": 5,
        }

        score = score_plan(case, plan, trusted_filters=[])

        self.assertGreaterEqual(score["total"], 0.99)
        self.assertEqual(1.0, score["parts"]["aggregation_order_limit"])

    def test_validator_rejects_rank_without_aggregation_order_and_limit(self):
        plan = {
            "tool": "sql_query",
            "task_type": "rank",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": ["Target Gene"],
            "aggregations": [],
            "order_by": [],
        }

        errors = PlanContractValidator().validate(plan, trusted_filters=[])

        codes = {error["code"] for error in errors}
        self.assertIn("rank_missing_aggregation", codes)
        self.assertIn("rank_missing_order_by", codes)
        self.assertIn("rank_missing_limit", codes)

    def test_validator_rejects_missing_trusted_filter(self):
        plan = {
            "tool": "sql_query",
            "task_type": "list",
            "tables": ["sigs"],
            "filters": [],
            "select": ["Target Pest"],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
        }
        trusted = [{"column": "Target Gene", "operator": "=", "value": "Snf7"}]

        errors = PlanContractValidator().validate(plan, trusted_filters=trusted)

        self.assertEqual("missing_trusted_filter", errors[0]["code"])
        self.assertEqual(["filters"], errors[0]["path"])

    def test_non_sql_plans_ignore_trusted_filters(self):
        case = {
            "expected_tool": "answer",
            "expected_shape": "explain",
            "expected_tables": [],
        }
        plan = {
            "tool": "answer",
            "task_type": "explain",
            "tables": [],
            "filters": [],
        }
        trusted = [{"column": "Target Gene", "operator": "=", "value": "Snf7"}]

        score = score_plan(case, plan, trusted_filters=trusted)
        errors = PlanContractValidator().validate(plan, trusted_filters=trusted)

        self.assertEqual(1.0, score["parts"]["filters"])
        self.assertEqual([], errors)

    def test_plan_guard_and_repair_gate_interfaces(self):
        guarded = PlanGuard.guard(
            {
                "tool": "sql_query",
                "task_type": "rank",
                "tables": ["higs"],
                "filters": [{"column": "RNA Type", "operator": "IS NOT", "value": "x"}],
                "select": ["Target Gene"],
                "group_by": ["Target Gene"],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                "order_by": [],
            }
        )
        self.assertEqual(5, guarded["limit"])
        self.assertEqual("count", guarded["order_by"][0]["column"])
        self.assertIsNone(guarded["filters"][0]["value"])

        self.assertFalse(RepairGate.should_repair(
            {"question": "Explain RNAi concept", "layer": "T8"},
            {"tool": "answer", "task_type": "explain"},
            [],
            [{"column": "Target Gene", "operator": "=", "value": "Snf7"}],
        ))
        self.assertTrue(RepairGate.should_repair(
            {"question": "Rank HIGS genes", "layer": "T7"},
            {"tool": "sql_query", "task_type": "rank", "tables": [], "filters": [], "aggregations": [], "order_by": []},
            [{"code": "missing_tables"}],
            [],
        ))

    def test_run_cases_exposes_raw_and_guarded_scores(self):
        case = {
            "id": "fixture-guarded-score",
            "question": "Show top target genes in HIGS.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }

        def fake_llm(_case, _config, _evidence):
            return {
                "goal": "rank",
                "sql_plan": {
                    "tool": "sql_query",
                    "task_type": "rank",
                    "tables": ["higs"],
                    "filters": [],
                    "select": ["Target Gene"],
                    "group_by": ["Target Gene"],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "order_by": [],
                },
            }

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases([case], [_select_configs("llm_only")[0]], repair_mode="off")

        item = results["cases"][0]["llm_only"]
        self.assertIn("raw_score", item["first_pass"])
        self.assertIn("guarded_score", item["first_pass"])
        self.assertLess(item["first_pass"]["raw_score"]["total"], item["first_pass"]["guarded_score"]["total"])
        self.assertEqual(item["first_pass"]["guarded_score"], item["first_pass"]["score"])

    def test_repeat_aggregation_reports_mean_and_std(self):
        run_results = [
            {
                "generated_at": "run-1",
                "elapsed_seconds": 10.0,
                "case_count": 40,
                "adapter": "heuristic",
                "case_set": "v13_5",
                "repair_mode": "off",
                "workers": 16,
                "configs_requested": "llm_only",
                "configs": {
                    "llm_only": {
                        "raw_plan_score_mean": 0.4,
                        "raw_plan_score_std": 0.0,
                        "normalized_guarded_score_mean": 0.5,
                        "normalized_guarded_score_std": 0.0,
                        "first_pass_mean": 0.5,
                        "first_pass_std": 0.0,
                        "repaired_mean": 0.5,
                        "repaired_std": 0.0,
                        "repair_delta": 0.0,
                        "repair_attempt_rate": 0.0,
                        "repair_accept_rate": 0.0,
                        "case_count": 40,
                    }
                },
            },
            {
                "generated_at": "run-2",
                "elapsed_seconds": 12.0,
                "case_count": 40,
                "adapter": "heuristic",
                "case_set": "v13_5",
                "repair_mode": "off",
                "workers": 16,
                "configs_requested": "llm_only",
                "configs": {
                    "llm_only": {
                        "raw_plan_score_mean": 0.6,
                        "raw_plan_score_std": 0.0,
                        "normalized_guarded_score_mean": 0.8,
                        "normalized_guarded_score_std": 0.0,
                        "first_pass_mean": 0.8,
                        "first_pass_std": 0.0,
                        "repaired_mean": 0.8,
                        "repaired_std": 0.0,
                        "repair_delta": 0.0,
                        "repair_attempt_rate": 0.0,
                        "repair_accept_rate": 0.0,
                        "case_count": 40,
                    }
                },
            },
        ]

        result = _aggregate_repeat_results(run_results)

        self.assertEqual(2, result["repeat_count"])
        self.assertEqual(0.5, result["configs"]["llm_only"]["raw_plan_score_mean"])
        self.assertEqual(0.1, result["configs"]["llm_only"]["raw_plan_score_std"])
        self.assertEqual(0.65, result["configs"]["llm_only"]["normalized_guarded_score_mean"])
        self.assertEqual(0.15, result["configs"]["llm_only"]["normalized_guarded_score_std"])
        self.assertEqual(2, len(result["run_summaries"]))

    def test_ablation_reports_delta_without_reference_override(self):
        case = {
            "id": "fixture-rank",
            "question": "Show top target genes in HIGS.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }
        weak_plan = {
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
        strong_plan = {
            "tool": "sql_query",
            "task_type": "rank",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": ["Target Gene"],
            "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
            "order_by": [{"column": "count", "direction": "DESC"}],
            "limit": 5,
        }
        responses = {
            "baseline": {"goal": "list", "sql_plan": weak_plan},
            "with_reference": {"goal": "rank", "sql_plan": strong_plan},
        }

        def fake_llm(_case, config, _evidence):
            return responses["with_reference" if config.build_reference_plan else "baseline"]

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases(
            [case],
            [
                ToolImpactConfig(name="baseline"),
                ToolImpactConfig(name="with_reference", build_reference_plan=True),
            ],
            repair_mode="off",
        )

        baseline = results["configs"]["baseline"]["first_pass_mean"]
        with_reference = results["configs"]["with_reference"]["first_pass_mean"]
        self.assertGreater(with_reference, baseline)
        self.assertTrue(results["cases"][0]["with_reference"]["reference_plan"])
        self.assertEqual(strong_plan, results["cases"][0]["with_reference"]["first_pass"]["plan"])
        self.assertEqual(strong_plan, results["cases"][0]["with_reference"]["repaired"]["plan"])

    def test_run_cases_reports_contract_error_summary(self):
        case = {
            "id": "fixture-validate",
            "question": "Rank HIGS genes.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [{"column": "Target Gene", "operator": "=", "value": "Snf7"}],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }

        def fake_llm(_case, _config, _evidence):
            return {
                "goal": "rank",
                "sql_plan": {
                    "tool": "sql_query",
                    "task_type": "rank",
                    "tables": [],
                    "filters": [],
                    "select": ["Target Gene"],
                    "group_by": ["Target Gene"],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "order_by": [{"column": "count", "direction": "DESC"}],
                    "limit": 5,
                },
            }

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases(
            [case],
            [
                ToolImpactConfig(name="baseline"),
                ToolImpactConfig(name="validate_contract", validate_plan_contract=True),
            ],
            repair_mode="off",
        )

        summary = results["contract_errors"]["first_pass"]["validate_contract"]
        self.assertGreater(summary["case_error_rate"], 0.0)
        self.assertIn("missing_tables", summary["error_counts"])

    def test_repair_mode_reduces_errors_and_improves_score(self):
        case = {
            "id": "fixture-repair",
            "question": "Rank HIGS genes.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }

        def fake_llm(_case, _config, _evidence):
            return {
                "goal": "list",
                "sql_plan": {
                    "tool": "sql_query",
                    "task_type": "list",
                    "tables": [],
                    "filters": [],
                    "select": ["Target Gene"],
                    "group_by": [],
                    "aggregations": [],
                    "order_by": [],
                    "limit": 50,
                },
            }

        def fake_repair(_case, _config, _evidence, _first_plan, _errors):
            return {
                "goal": "rank",
                "sql_plan": {
                    "tool": "sql_query",
                    "task_type": "rank",
                    "tables": ["higs"],
                    "filters": [],
                    "select": ["Target Gene"],
                    "group_by": ["Target Gene"],
                    "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                    "order_by": [{"column": "count", "direction": "DESC"}],
                    "limit": 5,
                },
            }

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm, repair_adapter=fake_repair)
        results = runner.run_cases(
            [case],
            [ToolImpactConfig(name="validate_contract", validate_plan_contract=True)],
            repair_mode="errors",
        )

        config_result = results["cases"][0]["validate_contract"]
        self.assertTrue(config_result["repair"]["attempted"])
        self.assertTrue(config_result["repair"]["accepted"])
        self.assertGreater(config_result["repaired"]["score"]["total"], config_result["first_pass"]["score"]["total"])
        self.assertEqual(0, len(config_result["repaired"]["contract_errors"]))
        self.assertGreater(results["configs"]["validate_contract"]["repair_delta"], 0.0)

    def test_repair_gate_ignores_select_only_diff_without_errors(self):
        case = {"question": "List HIGS records.", "layer": "T4"}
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

        self.assertFalse(_should_repair(case, plan, [], []))

    def test_repair_gate_flags_high_value_shape_conflict(self):
        case = {"question": "Show top target genes in HIGS.", "layer": "T4"}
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

        self.assertTrue(_should_repair(case, plan, [], []))

    def test_skeleton_adjudication_repairs_semantic_shape_conflict(self):
        case = {
            "id": "fixture-skeleton-adjudicate",
            "question": "Show top target genes in HIGS.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_filters": [],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }
        first_plan = {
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
        skeleton_plan = {
            "tool": "sql_query",
            "task_type": "rank",
            "tables": ["higs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": ["Target Gene"],
            "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
            "order_by": [{"column": "count", "direction": "DESC"}],
            "limit": 5,
            "metadata": {"locked_fields": ["task_type", "tables", "group_by", "aggregations", "order_by"]},
        }

        class FakeEvidenceBuilder:
            def build(self, _case, _config):
                return {"query": _case["question"], "reference_plan": skeleton_plan}

        def fake_llm(_case, _config, _evidence):
            return {"goal": "list", "sql_plan": first_plan}

        def fake_adjudicator(_case, _config, _evidence, _first_plan, _errors):
            return {
                "decision": "use_skeleton",
                "selected_source": "skeleton",
                "confidence": 0.9,
                "final_plan": skeleton_plan,
                "decision_reasons": [
                    {
                        "field": "task_type",
                        "llm_value": "list",
                        "skeleton_value": "rank",
                        "chosen": "rank",
                        "reason": "query asks top target genes",
                    }
                ],
            }

        runner = ToolImpactAblationRunner(
            llm_adapter=fake_llm,
            repair_adapter=fake_adjudicator,
            evidence_builder=FakeEvidenceBuilder(),
        )
        results = runner.run_cases(
            [case],
            [ToolImpactConfig(name="llm_only")],
            repair_mode="skeleton-adjudicate",
        )

        item = results["cases"][0]["llm_only"]
        self.assertTrue(item["repair"]["attempted"])
        self.assertTrue(item["repair"]["accepted"])
        self.assertEqual("rank", item["repaired"]["plan"]["task_type"])
        self.assertGreater(item["repaired"]["score"]["total"], item["first_pass"]["score"]["total"])
        self.assertEqual("skeleton", item["repair"]["selected_source"])

    def test_skeleton_adjudication_ignores_select_only_conflict(self):
        case = {
            "id": "fixture-select-only",
            "question": "List HIGS records.",
            "expected_tool": "sql_query",
            "expected_shape": "list",
            "expected_tables": ["higs"],
            "expected_select": ["Target Gene"],
        }
        first_plan = {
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
        skeleton_plan = dict(first_plan)
        skeleton_plan["select"] = ["Target Gene", "Pest Species"]

        class FakeEvidenceBuilder:
            def build(self, _case, _config):
                return {"query": _case["question"], "reference_plan": skeleton_plan}

        def fake_llm(_case, _config, _evidence):
            return {"goal": "list", "sql_plan": first_plan}

        def fail_if_called(*_args):
            raise AssertionError("select-only diff must not call adjudicator")

        runner = ToolImpactAblationRunner(
            llm_adapter=fake_llm,
            repair_adapter=fail_if_called,
            evidence_builder=FakeEvidenceBuilder(),
        )
        results = runner.run_cases(
            [case],
            [ToolImpactConfig(name="llm_only")],
            repair_mode="skeleton-adjudicate",
        )

        item = results["cases"][0]["llm_only"]
        self.assertFalse(item["repair"]["attempted"])
        self.assertEqual(first_plan, item["repaired"]["plan"])

    def test_select_configs_limits_to_requested_three(self):
        configs = _select_configs("llm_only,trusted_slots,resolve_intent")
        self.assertEqual(["llm_only", "trusted_slots", "resolve_intent"], [config.name for config in configs])

    def test_select_configs_default_final_plan_generate_set(self):
        configs = _select_configs("llm_only,semantic_ir_plus_slots,resolve_intent_full")
        self.assertEqual(["llm_only", "semantic_ir_plus_slots", "resolve_intent_full"], [config.name for config in configs])
        self.assertTrue(configs[1].resolve_semantic_ir)
        self.assertTrue(configs[1].bind_trusted_slots)

    def test_select_configs_supports_split_resolve_intent_configs(self):
        configs = _select_configs("route_prior_only,semantic_ir_only,route_prior_plus_slots,semantic_ir_plus_slots,resolve_intent_full")
        self.assertEqual(
            [
                "route_prior_only",
                "semantic_ir_only",
                "route_prior_plus_slots",
                "semantic_ir_plus_slots",
                "resolve_intent_full",
            ],
            [config.name for config in configs],
        )
        self.assertTrue(configs[0].resolve_route_prior)
        self.assertTrue(configs[1].resolve_semantic_ir)
        self.assertTrue(configs[2].bind_trusted_slots)
        self.assertTrue(configs[4].resolve_route_prior)
        self.assertTrue(configs[4].resolve_semantic_ir)

    def test_load_cases_supports_v13_5_suite(self):
        cases = _load_cases("v13_5", DEFAULT_CASES_PATH_V13_5)
        self.assertEqual(40, len(cases))
        self.assertEqual("V13.5-001", cases[0]["id"])
        self.assertEqual("V13.5-040", cases[-1]["id"])

    def test_load_cases_supports_plan_generate_adversarial_suite(self):
        cases = _load_cases("plan_generate_adversarial", DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL)
        self.assertEqual(20, len(cases))
        self.assertEqual("PGADV-001", cases[0]["id"])
        self.assertEqual("PGADV-020", cases[-1]["id"])
        self.assertTrue(any(case.get("expected_tool") == "answer" for case in cases))
        self.assertTrue(any(case.get("expected_tool") == "clarify" for case in cases))

    def test_run_cases_reports_layer_breakdown(self):
        case = {
            "id": "fixture-layer",
            "layer": "T3",
            "question": "List HIGS records.",
            "expected_tool": "sql_query",
            "expected_shape": "list",
            "expected_tables": ["higs"],
            "expected_select": ["Target Gene"],
        }

        def fake_llm(_case, config, _evidence):
            if config.name == "llm_only":
                return {"goal": "list", "sql_plan": {"tool": "sql_query", "task_type": "list", "tables": [], "filters": [], "select": [], "group_by": [], "aggregations": [], "order_by": [], "limit": 50}}
            if config.name == "trusted_slots":
                return {"goal": "list", "sql_plan": {"tool": "sql_query", "task_type": "list", "tables": ["higs"], "filters": [], "select": ["Target Gene"], "group_by": [], "aggregations": [], "order_by": [], "limit": 50}}
            return {"goal": "list", "sql_plan": {"tool": "sql_query", "task_type": "list", "tables": ["higs"], "filters": [], "select": ["Target Gene"], "group_by": [], "aggregations": [], "order_by": [], "limit": 50}}

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases(
            [case],
            [
                ToolImpactConfig(name="llm_only"),
                ToolImpactConfig(name="trusted_slots"),
                ToolImpactConfig(name="resolve_intent"),
            ],
            repair_mode="off",
        )

        layer_breakdown = results["layers"]["first_pass"]["T3"]
        self.assertIn("llm_only", layer_breakdown)
        self.assertIn("trusted_slots", layer_breakdown)
        self.assertIn("resolve_intent", layer_breakdown)
        self.assertIn("delta_vs_base", layer_breakdown)
        self.assertGreater(layer_breakdown["delta_vs_base"]["resolve_intent"], 0.0)
        self.assertEqual("fixture-layer", results["case_impacts"]["first_pass"]["resolve_intent"]["helped"][0]["id"])

    def test_run_cases_exposes_plan_generate_result(self):
        case = {
            "id": "fixture-plan-generate-result",
            "layer": "T3",
            "question": "List HIGS records.",
            "expected_tool": "sql_query",
            "expected_shape": "list",
            "expected_tables": ["higs"],
            "expected_select": ["Target Gene"],
        }

        def fake_llm(_case, _config, _evidence):
            return {
                "goal": "list",
                "sql_plan": {
                    "tool": "query_database",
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

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases([case], [_select_configs("llm_only")[0]], repair_mode="off")

        plan_generate_result = results["cases"][0]["llm_only"]["plan_generate_result"]
        self.assertEqual("query_database", plan_generate_result["raw_plan"]["tool"])
        self.assertEqual("sql_query", plan_generate_result["normalized_plan"]["tool"])
        self.assertEqual("sql_query", plan_generate_result["guarded_plan"]["tool"])
        self.assertIn("raw_plan_score", plan_generate_result["score_trace"])
        self.assertEqual("llm_only", plan_generate_result["metadata"]["planner_config"])
        self.assertTrue(plan_generate_result["metadata"]["extractable_plan"])
        self.assertFalse(plan_generate_result["metadata"]["planner_failed"])

    def test_run_cases_exposes_adapter_error_diagnostics(self):
        case = {
            "id": "fixture-adapter-error",
            "layer": "T3",
            "question": "List HIGS records.",
            "expected_tool": "sql_query",
            "expected_shape": "list",
            "expected_tables": ["higs"],
        }

        def fake_llm(_case, _config, _evidence):
            return {"goal": "", "tool_chain": [], "sql_plan": {}, "confidence": 0.0, "error": "api_key_missing"}

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        results = runner.run_cases([case], [_select_configs("llm_only")[0]], repair_mode="off")
        config = results["configs"]["llm_only"]
        payload = results["cases"][0]["llm_only"]
        plan_generate_result = payload["plan_generate_result"]

        self.assertEqual(1.0, config["llm_error_rate"])
        self.assertEqual(0.0, config["planner_extract_success_rate"])
        self.assertEqual(1.0, config["planner_failure_rate"])
        self.assertEqual({"api_key_missing": 1}, config["adapter_error_counts"])
        self.assertEqual("api_key_missing", payload["adapter_error"])
        self.assertEqual("api_key_missing", plan_generate_result["metadata"]["adapter_error"])
        self.assertFalse(plan_generate_result["metadata"]["extractable_plan"])
        self.assertTrue(plan_generate_result["metadata"]["planner_failed"])

    def test_parallel_workers_keep_case_order(self):
        case_a = {
            "id": "fixture-a",
            "question": "List HIGS records.",
            "expected_tool": "sql_query",
            "expected_shape": "list",
            "expected_tables": ["higs"],
            "expected_select": ["Target Gene"],
        }
        case_b = {
            "id": "fixture-b",
            "question": "Rank HIGS genes.",
            "expected_tool": "sql_query",
            "expected_shape": "rank",
            "expected_tables": ["higs"],
            "expected_select": ["Target Gene"],
            "expected_group_by": ["Target Gene"],
            "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        }

        def fake_llm(case, _config, _evidence):
            if case["id"] == "fixture-a":
                return {"goal": "list", "sql_plan": {"tool": "sql_query", "task_type": "list", "tables": ["higs"], "filters": [], "select": ["Target Gene"], "group_by": [], "aggregations": [], "order_by": [], "limit": 50}}
            return {"goal": "rank", "sql_plan": {"tool": "sql_query", "task_type": "rank", "tables": ["higs"], "filters": [], "select": ["Target Gene"], "group_by": ["Target Gene"], "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}], "order_by": [{"column": "count", "direction": "DESC"}], "limit": 5}}

        runner = ToolImpactAblationRunner(llm_adapter=fake_llm)
        serial = runner.run_cases([case_a, case_b], [_select_configs("llm_only")[0]], repair_mode="off", workers=1)
        parallel = runner.run_cases([case_a, case_b], [_select_configs("llm_only")[0]], repair_mode="off", workers=2)

        self.assertEqual(["fixture-a", "fixture-b"], [case["id"] for case in serial["cases"]])
        self.assertEqual(["fixture-a", "fixture-b"], [case["id"] for case in parallel["cases"]])
        self.assertEqual(serial["cases"][0]["llm_only"]["first_pass"]["plan"], parallel["cases"][0]["llm_only"]["first_pass"]["plan"])


if __name__ == "__main__":
    unittest.main()
