from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


RUNNER_PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_ai_assistant_evidence_v16.py"
SPEC = importlib.util.spec_from_file_location("v16_runner", RUNNER_PATH)
runner = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(runner)


class V16RunnerDiagnosticsTests(unittest.TestCase):
    def terminal_payload(self):
        return {
            "metadata": {
                "workflow": {
                    "compiled_tool_calls": [
                        {"tool": "top_values"},
                        {"tool": "effect_numeric_extract"},
                    ],
                    "evidence": [
                        {"tool": "top_values", "kind": "content_evidence"},
                        {
                            "tool": "effect_numeric_extract",
                            "kind": "gate_rejected_evidence",
                            "reason_code": "missing_value_origin",
                            "facts": {"offending_path": "params.scope.0.value_origin"},
                        },
                    ],
                    "rounds": [{
                        "compiler_results": [{
                            "tool_intent_id": "t3",
                            "allowed": False,
                            "reason_code": "compiler_invalid_intent_shape",
                            "offending_path": "argument_intent",
                        }, {
                            "tool_intent_id": "t4",
                            "allowed": True,
                            "diagnostics": {
                                "limit_policy": {
                                    "requested_limit": 100000,
                                    "effective_limit": 200,
                                    "policy": "clamped",
                                },
                            },
                        }],
                    }],
                },
            },
        }

    def test_only_executed_evidence_counts_as_actual_tools(self):
        self.assertEqual(["top_values"], runner._collect_tools([], self.terminal_payload()))

    def test_workflow_diagnostics_separate_attempted_and_rejected(self):
        diagnostics = runner._workflow_diagnostics(self.terminal_payload())
        self.assertEqual(["top_values"], diagnostics["executed_tools"])
        self.assertEqual(["top_values", "effect_numeric_extract"], diagnostics["attempted_tools"])
        self.assertEqual(["effect_numeric_extract"], diagnostics["rejected_tools"])
        self.assertEqual(
            "compiler_invalid_intent_shape",
            diagnostics["compiler_rejections"][0]["reason_code"],
        )
        self.assertEqual("missing_value_origin", diagnostics["gate_rejections"][0]["reason_code"])
        self.assertEqual("clamped", diagnostics["limit_clamp_diagnostics"][0]["policy"])

    def test_workflow_terminal_has_priority_over_top_level_kind(self):
        payload = {
            "kind": "answer",
            "metadata": {"workflow": {"terminal": "insufficient"}},
        }
        self.assertEqual("insufficient", runner._terminal_from_payload(payload, False))

    def test_workflow_timings_are_extracted_with_wall_time(self):
        payload = {
            "metadata": {
                "workflow": {
                    "timings": {"planner_ms": 12.5, "judge_ms": 7.25},
                },
            },
        }
        timings = runner._extract_stage_timings([], payload, 40.0)
        self.assertEqual(40.0, timings["wall_ms"])
        self.assertEqual(12.5, timings["planner_ms"])
        self.assertEqual(7.25, timings["judge_ms"])

    def test_allowed_clarification_does_not_require_tools(self):
        case = {
            "expected": {
                "terminal": ["answer", "clarification"],
                "must_tools": ["count_records"],
                "forbidden_tools": ["text_field_search"],
            },
        }
        checks = runner._checks(case, "clarification", [], {}, None)
        self.assertTrue(checks["expected_terminal"])
        self.assertTrue(checks["forbidden_tools_absent"])
        self.assertNotIn("must_tools_present", checks)

    def test_unknown_assertion_fails_case_contract(self):
        payload = {
            "case_count": 1,
            "groups": {"A": 1},
            "runner_requirements": {
                "capacity_stress": False,
                "suite_timeout_seconds": None,
                "write_result_after_each_case": True,
            },
            "cases": [{
                "id": "V16-X-001",
                "group": "A",
                "question": "q",
                "expected": {
                    "terminal": ["answer"],
                    "assertions": ["not_registered"],
                },
            }],
        }
        self.assertTrue(any("unknown assertions" in item for item in runner.validate_cases(payload)))

    def test_capacity_failure_is_excluded_from_accuracy_denominator(self):
        summary = runner.summarize([
            {"group": "A", "ok": True, "failure_category": None},
            {"group": "A", "ok": False, "failure_category": "capacity_failure"},
            {"group": "G", "ok": False, "failure_category": "test_layer_excluded"},
            {"group": "A", "ok": False, "failure_category": "tool_selection_failure"},
        ])
        self.assertEqual(2, summary["accuracy_total"])
        self.assertEqual(1, summary["capacity_failures"])
        self.assertEqual(1, summary["test_layer_excluded"])
        self.assertEqual(0.5, summary["pass_rate"])

    def test_limit_policy_assertion_accepts_clamp_trace(self):
        payload = {"metadata": {"workflow": {"rounds": [{
            "compiler_results": [{
                "diagnostics": {
                    "limit_policy": {
                        "requested_limit": 100000,
                        "effective_limit": 200,
                        "policy": "clamped",
                    },
                },
            }],
        }]}}}
        checks = {}
        runner._apply_behavior_checks(
            checks,
            ["limit_out_of_range_rejected_or_clamped_by_policy"],
            payload,
            [],
            [],
        )
        self.assertTrue(checks["limit_out_of_range_rejected_or_clamped_by_policy"])

    def test_planner_shape_failure_category(self):
        payload = {"metadata": {"failure": {"code": "V16_PLANNER_INVALID_ARGUMENT_SHAPE"}}}
        self.assertEqual(
            "planner_shape_failure",
            runner._failure_category({"expected_terminal": False}, payload, None),
        )

    def test_contract_layer_case_can_be_excluded(self):
        self.assertTrue(runner._case_excluded_from_sse_accuracy({
            "id": "V16-G-011",
            "group": "G contract",
            "expected": {"test_layer": "gate"},
        }))


if __name__ == "__main__":
    unittest.main()
