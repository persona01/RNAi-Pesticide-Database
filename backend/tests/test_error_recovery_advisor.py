from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.error_recovery_advisor import (  # noqa: E402
    BUSY_MESSAGE,
    ErrorRecoveryAdvisor,
    build_database_context,
    busy_response,
    correction_response,
)
from services.contracts.plan import FilterSpec  # noqa: E402
from tests.contract_fixtures import query_plan  # noqa: E402


class ErrorRecoveryAdvisorTests(unittest.TestCase):
    def test_suggest_query_corrections_normalizes_llm_candidates(self):
        def fake_llm(_messages, temperature=0.2):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"candidates": ["Show SIGS records for Spodoptera exigua.", "Compare RNA Type by Knockdown Efficiency.", "Show SIGS records for Spodoptera exigua."]}'
                        }
                    }
                ]
            }

        result = ErrorRecoveryAdvisor(llm_call=fake_llm).suggest_query_corrections(
            "bad query",
            "invalid_query_plan",
            "Plan contains invalid or missing tables.",
            {"tables": []},
        )
        self.assertEqual(
            ["Show SIGS records for Spodoptera exigua.", "Compare RNA Type by Knockdown Efficiency."],
            result.candidates,
        )

    def test_correction_response_is_v2_clarification(self):
        response = correction_response("query records", "invalid_query_plan", ["Show dsRNA records."])

        self.assertEqual("clarification", response.kind)
        self.assertEqual("2.0", response.contract_version)
        self.assertEqual("Show dsRNA records.", response.options[0]["value"])
        self.assertEqual("invalid_query_plan", response.metadata["error_code"])

    def test_busy_response_is_retryable_v2_error(self):
        response = busy_response("original query", {"source": "test"})

        self.assertEqual("error", response.kind)
        self.assertEqual(BUSY_MESSAGE, response.message)
        self.assertEqual("MODEL_BUSY", response.code)
        self.assertTrue(response.retryable)
        self.assertNotIn("Traceback", response.message)

    def test_database_context_is_schema_only(self):
        plan = query_plan(
            filters=(
                FilterSpec(
                    column="RNA Type",
                    operator="=",
                    value="dsRNA",
                    source_candidate_id="trusted-rna-type",
                ),
            )
        )

        context = build_database_context(
            hints={
                "table_hints": ["sigs"],
                "value_mappings": [{"column": "RNA Type", "value": "dsRNA", "matched_alias": "dsRNA"}],
            },
            plan=plan,
        )

        self.assertIn("tables", context)
        self.assertNotIn("rows", context)
        self.assertNotIn("sql_result", context)
        self.assertEqual(["sigs"], context["recognized_tables"])
        self.assertEqual(["sigs"], context["plan_summary"]["tables"])
        self.assertEqual("data.query_records", context["plan_summary"]["tool"])


if __name__ == "__main__":
    unittest.main()
