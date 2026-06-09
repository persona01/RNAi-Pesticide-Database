from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from scripts.prototypes.plan_implement.models import ImplementationRequest  # noqa: E402
from scripts.prototypes.plan_implement.plan_implementer import PlanImplementer  # noqa: E402
from scripts.prototypes.plan_implement.tool_chain_compiler import ToolChainCompiler  # noqa: E402
from scripts.prototypes.plan_implement.eval_plan_implement import _implement_all  # noqa: E402


class PlanImplementPrototypeTests(unittest.TestCase):
    def setUp(self):
        self.implementer = PlanImplementer()

    def test_rank_adds_count_order_and_limit(self):
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="rank",
            tables=["sigs"],
            group_by=["Target Gene"],
            limit=None,
        ))

        plan = result.implemented_plan
        self.assertEqual([{"function": "COUNT", "column": "*", "alias": "count"}], plan["aggregations"])
        self.assertEqual(["Target Gene"], plan["group_by"])
        self.assertEqual([{"column": "count", "direction": "DESC"}], plan["order_by"])
        self.assertEqual(5, plan["limit"])
        self.assertEqual([], result.contract_errors)

    def test_distribution_reuses_aggregation_without_forcing_top_limit(self):
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="distribution",
            tables=["sigs"],
            group_by=["RNA Type"],
        ))

        plan = result.implemented_plan
        self.assertEqual(["RNA Type"], plan["group_by"])
        self.assertEqual([{"function": "COUNT", "column": "*", "alias": "count"}], plan["aggregations"])
        self.assertEqual([{"column": "count", "direction": "DESC"}], plan["order_by"])
        self.assertNotIn("limit", plan)

    def test_count_adds_count_aggregation_and_limit_one(self):
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="count",
            tables=["sigs"],
        ))

        self.assertEqual([{"function": "COUNT", "column": "*", "alias": "count"}], result.implemented_plan["aggregations"])
        self.assertEqual(1, result.implemented_plan["limit"])
        self.assertEqual([], result.contract_errors)

    def test_list_preserves_legal_select(self):
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="list",
            tables=["sigs"],
            select=["Target Gene", "Reference"],
        ))

        self.assertEqual(["Target Gene", "Reference"], result.implemented_plan["select"])
        self.assertEqual([], result.contract_errors)

    def test_trusted_filters_are_merged_and_presence_is_preserved(self):
        trusted = [{"column": "Reference", "operator": "IS NOT", "value": None}]
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="list",
            tables=["sigs"],
            metadata={"trusted_constraints": {"filters": trusted}},
        ))

        self.assertIn(trusted[0], result.implemented_plan["filters"])
        self.assertEqual([], result.contract_errors)

    def test_compare_contract_sets_axis_projection_without_mixing_shared_filters(self):
        contract = {
            "compare_axis": "RNA Type",
            "cohorts": [
                {"value": "dsRNA", "filters": [{"column": "RNA Type", "operator": "=", "value": "dsRNA"}]},
                {"value": "siRNA", "filters": [{"column": "RNA Type", "operator": "=", "value": "siRNA"}]},
            ],
            "shared_constraints": [{"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"}],
        }
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="compare",
            tables=["sigs"],
            filters=[{"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"}],
            metadata={"compare_contract": contract},
        ))

        plan = result.implemented_plan
        self.assertEqual(["RNA Type"], plan["select"])
        self.assertEqual(["RNA Type"], plan["group_by"])
        self.assertEqual(contract, plan["metadata"]["compare_contract"])
        self.assertEqual([{"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"}], plan["filters"])
        self.assertEqual([], result.contract_errors)

    def test_non_sql_plan_uses_non_sql_chain(self):
        steps = [step.name for step in ToolChainCompiler().compile(ImplementationRequest(tool="answer", task_type="explain"))]
        self.assertEqual(["normalize", "validate_non_sql_contract"], steps)
        result = self.implementer.implement(ImplementationRequest(tool="answer", task_type="explain", metadata={"text": "x"}))
        self.assertEqual("answer", result.implemented_plan["tool"])
        self.assertEqual([], result.contract_errors)

    def test_trace_records_steps_and_artifacts(self):
        result = self.implementer.implement(ImplementationRequest(
            tool="sql_query",
            task_type="rank",
            tables=["sigs"],
            group_by=["Target Gene"],
        ))

        trace = result.trace.to_dict()
        self.assertGreaterEqual(len(trace["steps"]), 7)
        self.assertIn("resolved_group_by", trace["artifacts"])
        self.assertEqual("normalize", trace["steps"][0]["name"])

    def test_invalid_request_returns_errors_without_uncaught_exception(self):
        result = self.implementer.implement(ImplementationRequest(tool="sql_query", task_type="rank"))

        codes = {error["code"] for error in result.contract_errors}
        self.assertIn("missing_tables", codes)

    def test_request_can_be_inferred_from_evidence_when_raw_plan_is_empty(self):
        request = ImplementationRequest.from_plan({}, evidence={
            "trusted_slots": {"tables": ["higs"], "filters": [], "compare_contract": {}},
            "semantic_ir": {
                "shape": "rank",
                "tables": ["higs"],
                "group_by": ["Target Gene"],
            },
        })
        result = self.implementer.implement(request)

        self.assertEqual("sql_query", result.implemented_plan["tool"])
        self.assertEqual("rank", result.implemented_plan["task_type"])
        self.assertEqual(["higs"], result.implemented_plan["tables"])
        self.assertEqual(["Target Gene"], result.implemented_plan["group_by"])

    def test_plan_implement_summary_tracks_recovery_sources(self):
        config_name = "llm_only"
        planner_result = {
            "case_set": "fixture",
            "configs": {config_name: {}},
            "cases": [
                {
                    "id": "raw-plan",
                    "question": "List HIGS records.",
                    config_name: {
                        "plan_generate_result": {
                            "raw_plan": {"tool": "sql_query", "task_type": "list", "tables": ["higs"]},
                            "guarded_plan": {"tool": "sql_query", "task_type": "list", "tables": ["higs"]},
                            "metadata": {"extractable_plan": True, "planner_failed": False},
                            "evidence": {},
                        },
                        "first_pass": {"contract_errors": [], "llm_raw": {"goal": "list"}},
                    },
                },
                {
                    "id": "evidence-only",
                    "question": "Rank HIGS genes.",
                    config_name: {
                        "plan_generate_result": {
                            "raw_plan": {},
                            "guarded_plan": {},
                            "metadata": {"extractable_plan": False, "adapter_error": "api_key_missing", "planner_failed": True},
                            "evidence": {
                                "trusted_slots": {"tables": ["higs"], "filters": [], "compare_contract": {}},
                                "semantic_ir": {"shape": "rank", "tables": ["higs"], "group_by": ["Target Gene"]},
                            },
                        },
                        "adapter_error": "api_key_missing",
                        "planner_failed": True,
                        "first_pass": {"contract_errors": [{"code": "invalid_tool"}], "llm_raw": {"error": "api_key_missing"}},
                    },
                },
                {
                    "id": "mixed",
                    "question": "List SIGS records for Bemisia tabaci.",
                    config_name: {
                        "plan_generate_result": {
                            "raw_plan": {"tool": "sql_query", "task_type": "list", "tables": ["sigs"]},
                            "guarded_plan": {"tool": "sql_query", "task_type": "list", "tables": ["sigs"]},
                            "metadata": {"extractable_plan": True, "planner_failed": False},
                            "evidence": {
                                "trusted_slots": {
                                    "tables": ["sigs"],
                                    "filters": [{"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"}],
                                    "compare_contract": {},
                                }
                            },
                        },
                        "first_pass": {"contract_errors": [], "llm_raw": {"goal": "list"}},
                    },
                },
            ],
        }
        expected_cases = [
            {"id": "raw-plan", "expected_tool": "sql_query", "expected_shape": "list", "expected_tables": ["higs"]},
            {
                "id": "evidence-only",
                "expected_tool": "sql_query",
                "expected_shape": "rank",
                "expected_tables": ["higs"],
                "expected_group_by": ["Target Gene"],
                "expected_aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
            },
            {
                "id": "mixed",
                "expected_tool": "sql_query",
                "expected_shape": "list",
                "expected_tables": ["sigs"],
                "expected_filters": [{"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"}],
            },
        ]

        result = _implement_all(planner_result, workers=1, expected_cases=expected_cases)
        cases = result["cases"]
        stats = result["configs"][config_name]

        self.assertEqual("raw_plan", cases[0][config_name]["recovery_source"])
        self.assertEqual("evidence_only", cases[1][config_name]["recovery_source"])
        self.assertEqual("mixed", cases[2][config_name]["recovery_source"])
        self.assertEqual(round(1 / 3, 4), stats["llm_error_rate"])
        self.assertEqual(round(2 / 3, 4), stats["planner_extract_success_rate"])
        self.assertEqual(round(1 / 3, 4), stats["planner_failure_rate"])
        self.assertGreater(stats["evidence_only_recovery_rate"], 0)
        self.assertEqual(1.0, stats["implemented_success_rate"])


if __name__ == "__main__":
    unittest.main()
