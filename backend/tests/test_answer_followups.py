from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.answer_summarizer import AnswerSummarizer
from services.response_synthesizer import ResponseSynthesizer
from services.tool_executor import ToolResult


class AnswerFollowupTests(unittest.TestCase):
    def test_summarizer_adds_followup_questions(self):
        calls = []

        def fake_llm(messages, temperature=0.2):
            calls.append(messages[0]["content"])
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": ["Which pests have High efficiency?", "Which delivery methods are most common?", "Show related HIGS records."]}'
                            }
                        }
                    ]
                }
            return {"choices": [{"message": {"content": "## Query result\n\nFound **2** record(s)."}}]}

        summary = AnswerSummarizer(llm_call=fake_llm).summarize(
            {
                "question": "show sigs records",
                "tables": ["sigs"],
                "columns": ["Target Pest", "Knockdown Efficiency"],
                "rows": [{"Target Pest": "A", "Knockdown Efficiency": "High"}],
                "row_count": 1,
            }
        )

        self.assertIn("Found **2** record(s).", summary["markdown"])
        self.assertEqual(
            [
                "Which pests have High efficiency?",
                "Which delivery methods are most common?",
                "Show related HIGS records.",
            ],
            summary["followup_questions"],
        )
        self.assertEqual(2, len(calls))

    def test_summarizer_omits_malformed_followup_payload(self):
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {"choices": [{"message": {"content": "not json"}}]}
            return {"choices": [{"message": {"content": "No matching records were found."}}]}

        summary = AnswerSummarizer(llm_call=fake_llm).summarize({"row_count": 0, "rows": []})

        self.assertEqual([], summary["followup_questions"])

    def test_response_synthesizer_forwards_answer_followups_but_not_clarify(self):
        class FakeSummarizer:
            def summarize(self, _normalized, **kwargs):
                return {
                    "answer": "Found one record.",
                    "markdown": "## Query result\n\nFound one record.",
                    "followup_questions": ["Show related records?"],
                    "summarizer": "fake",
                    "summarizer_error": None,
                }

            def generate_followup_questions(self, _payload):
                return ["Ask a grounded follow-up?"]

        synthesizer = ResponseSynthesizer()
        synthesizer._summarizer = FakeSummarizer()

        sql_response = synthesizer.synthesize(
            {"tool": "sql_query", "tables": ["sigs"], "filters": [], "limit": 10},
            ToolResult(tool="sql_query", columns=["Target Pest"], rows=[{"Target Pest": "A"}]),
            "show records",
        )
        answer_response = synthesizer.synthesize(
            {"tool": "answer"},
            ToolResult(tool="answer", extra={"text": "SIGS is spray-induced gene silencing."}),
            "what is sigs",
        )
        clarify_response = synthesizer.synthesize(
            {"tool": "clarify"},
            ToolResult(tool="clarify", extra={"message": "Please clarify."}),
            "sigs",
        )

        self.assertEqual(["Show related records?"], sql_response["followup_questions"])
        self.assertEqual(["Ask a grounded follow-up?"], answer_response["followup_questions"])
        self.assertNotIn("followup_questions", clarify_response)

    def test_response_synthesizer_adds_followups_when_multi_task_has_no_results(self):
        class FakeSummarizer:
            def summarize_multi(self, _multi_result, **kwargs):
                return {
                    "answer": "No results.",
                    "markdown": "No results.",
                    "followup_questions": ["Try a simpler database query?"],
                    "summarizer": "fake",
                    "summarizer_error": None,
                }

            def generate_followup_questions(self, _payload):
                return ["Try a simpler database query?"]

        synthesizer = ResponseSynthesizer()
        synthesizer._summarizer = FakeSummarizer()

        response = synthesizer.synthesize_multi({"multi_task": True, "sub_results": []})

        self.assertEqual("answer", response["mode"])
        self.assertEqual(["Try a simpler database query?"], response["followup_questions"])


if __name__ == "__main__":
    unittest.main()
