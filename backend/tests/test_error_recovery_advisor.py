from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.error_recovery_advisor import (
    BUSY_MESSAGE,
    ErrorRecoveryAdvisor,
    build_database_context,
    busy_response,
    correction_response,
)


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

        self.assertEqual("en", result.language)
        self.assertEqual(
            ["Show SIGS records for Spodoptera exigua.", "Compare RNA Type by Knockdown Efficiency."],
            result.candidates,
        )

    def test_correction_response_language_policy(self):
        zh = correction_response("查询小菜蛾记录", "invalid_query_plan", ["列出小菜蛾的 SIGS 记录。"])
        en = correction_response("查询 dsRNA records", "invalid_query_plan", ["Show dsRNA records."])

        self.assertEqual("query_correction", zh["mode"])
        self.assertIn("你提出的问题不够精确", zh["content"])
        self.assertIn("Your question is not specific enough", en["content"])
        self.assertNotIn("followup_questions", zh)

    def test_busy_response_exposes_retry_query_without_internal_error_text(self):
        response = busy_response("original query", {"error": "internal detail"})

        self.assertEqual("error", response["mode"])
        self.assertEqual(BUSY_MESSAGE, response["content"])
        self.assertEqual("original query", response["retry_query"])
        self.assertNotIn("Traceback", response["content"])

    def test_database_context_is_schema_only(self):
        context = build_database_context(
            hints={
                "table_hints": ["sigs"],
                "value_mappings": [{"column": "RNA Type", "value": "dsRNA", "matched_alias": "dsRNA"}],
            },
            plan={"tables": ["sigs"], "filters": [{"column": "RNA Type", "operator": "=", "value": "dsRNA"}]},
        )

        self.assertIn("tables", context)
        self.assertNotIn("rows", context)
        self.assertNotIn("sql_result", context)
        self.assertEqual(["sigs"], context["recognized_tables"])


if __name__ == "__main__":
    unittest.main()
