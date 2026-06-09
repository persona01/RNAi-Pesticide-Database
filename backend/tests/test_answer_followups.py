from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.answer_summarizer import AnswerSummarizer
from services.contracts import ToolSuccess
from services.response_synthesizer import ResponseSynthesizer
from backend.tests.contract_fixtures import REQUEST_ID, answer_plan, clarify_plan, query_plan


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
            def summarize_structured(self, _normalized):
                return {
                    "answer": "Found one record.",
                    "markdown": "## Query result\n\nFound one record.",
                    "followup_questions": [],
                    "summarizer": "structured_markdown",
                    "summarizer_error": None,
                }

            def summarize(self, _normalized, **kwargs):
                return {
                    "answer": "Found one record.",
                    "markdown": "## Query result\n\nFound one record.",
                    "followup_questions": ["Show related records?"],
                    "summarizer": "fake",
                    "summarizer_error": None,
                }

            def generate_followup_questions(self, _payload):
                return {"followup_questions": ["Ask a grounded follow-up?"]}

        synthesizer = ResponseSynthesizer()
        synthesizer._summarizer = FakeSummarizer()

        sql_response = synthesizer.synthesize(
            query_plan(),
            ToolSuccess(
                contract_version="2.0",
                request_id=REQUEST_ID,
                tool="data.query_records",
                result_kind="rows",
                subplan_id="p1",
                columns=("Target Pest",),
                rows=({"Target Pest": "A"},),
            ),
            "show records",
        )
        answer_response = synthesizer.synthesize(
            answer_plan("SIGS is spray-induced gene silencing."),
            ToolSuccess(
                contract_version="2.0",
                request_id=REQUEST_ID,
                tool="assistant.answer_concept",
                result_kind="text",
                subplan_id="p1",
                metadata={"text": "SIGS is spray-induced gene silencing."},
            ),
            "what is sigs",
        )
        clarify_response = synthesizer.synthesize(
            clarify_plan("Please clarify."),
            ToolSuccess(
                contract_version="2.0",
                request_id=REQUEST_ID,
                tool="assistant.clarify",
                result_kind="clarification",
                subplan_id="p1",
                metadata={"message": "Please clarify."},
            ),
            "sigs",
        )

        self.assertEqual((), sql_response.followup_questions)
        self.assertEqual(("Ask a grounded follow-up?",), answer_response.followup_questions)
        self.assertEqual("clarification", clarify_response.kind)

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
                return {"followup_questions": ["Try a simpler database query?"]}

        synthesizer = ResponseSynthesizer()
        synthesizer._summarizer = FakeSummarizer()

        response = synthesizer.synthesize_multi(
            {"request_id": REQUEST_ID, "multi_task": True, "sub_results": []}
        )

        self.assertEqual("error", response.kind)
        self.assertEqual("NO_GROUNDED_RESULTS", response.code)







    def test_followup_backward_compat_plain_strings(self):
        """Test backward compatibility with plain string format."""
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": ["Show related HIGS records.", "Which delivery methods are most common?"]}'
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

        self.assertEqual(
            ["Show related HIGS records.", "Which delivery methods are most common?"],
            summary["followup_questions"],
        )

    def test_obvious_clarification_filter(self):
        """Test that obvious clarification patterns are filtered out by safety net."""
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": ["Which genes are you interested in?", "Show High efficiency records"]}'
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

        # "Which genes are you interested in?" should be filtered by _OBVIOUS_CLARIFICATION_RE
        self.assertEqual(
            ["Show High efficiency records"],
            summary["followup_questions"],
        )


if __name__ == "__main__":
    unittest.main()
