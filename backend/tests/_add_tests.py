# -*- coding: utf-8 -*-
with open("backend/tests/test_answer_followups.py", "r", encoding="utf-8") as f:
    content = f.read()

# Add new tests before "if __name__"
new_tests = '''
    def test_followup_executable_goes_to_followup_questions(self):
        """Test that executable questions go to followup_questions."""
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": [{"question": "Show High efficiency SIGS records", "executable": true}, {"question": "List records for Spodoptera exigua", "executable": true}]}'
                            }
                        }
                    ]
                }
            return {"choices": [{"message": {"content": "## Query result\\n\\nFound **2** record(s)."}}]}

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
            ["Show High efficiency SIGS records", "List records for Spodoptera exigua"],
            summary["followup_questions"],
        )
        self.assertEqual([], summary["clarification_options"])

    def test_followup_non_executable_goes_to_clarification_options(self):
        """Test that non-executable questions go to clarification_options."""
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": [{"question": "Which target gene are you interested in?", "executable": false}, {"question": "Show High efficiency SIGS records", "executable": true}]}'
                            }
                        }
                    ]
                }
            return {"choices": [{"message": {"content": "## Query result\\n\\nFound **2** record(s)."}}]}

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
            ["Show High efficiency SIGS records"],
            summary["followup_questions"],
        )
        self.assertEqual(
            [{"label": "Which target gene are you interested in?", "value": "Which target gene are you interested in?"}],
            summary["clarification_options"],
        )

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
            return {"choices": [{"message": {"content": "## Query result\\n\\nFound **2** record(s)."}}]}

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
        self.assertEqual([], summary["clarification_options"])

    def test_obvious_clarification_filter(self):
        """Test that obvious clarification patterns are filtered out."""
        def fake_llm(messages, temperature=0.2):
            if "follow-up questions" in messages[0]["content"]:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": '{"followup_questions": [{"question": "Which genes are you interested in?", "executable": true}, {"question": "Show High efficiency records", "executable": true}]}'
                            }
                        }
                    ]
                }
            return {"choices": [{"message": {"content": "## Query result\\n\\nFound **2** record(s)."}}]}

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

    def test_response_synthesizer_passes_clarification_options(self):
        """Test that ResponseSynthesizer passes clarification_options to response."""
        class FakeSummarizer:
            def summarize(self, _normalized, **kwargs):
                return {
                    "answer": "Found one record.",
                    "markdown": "## Query result\\n\\nFound one record.",
                    "followup_questions": ["Show related records?"],
                    "clarification_options": [{"label": "Which gene?", "value": "Which gene?"}],
                    "summarizer": "fake",
                    "summarizer_error": None,
                }

            def generate_followup_questions(self, _payload):
                return {
                    "followup_questions": ["Ask a grounded follow-up?"],
                    "clarification_options": [{"label": "Which gene?", "value": "Which gene?"}],
                }

        synthesizer = ResponseSynthesizer()
        synthesizer._summarizer = FakeSummarizer()

        sql_response = synthesizer.synthesize(
            {"tool": "sql_query", "tables": ["sigs"], "filters": [], "limit": 10},
            ToolResult(tool="sql_query", columns=["Target Pest"], rows=[{"Target Pest": "A"}]),
            "show records",
        )

        self.assertEqual(["Show related records?"], sql_response["followup_questions"])
        self.assertEqual(
            [{"label": "Which gene?", "value": "Which gene?"}],
            sql_response["clarification_options"],
        )
'''

content = content.replace(
    '''if __name__ == "__main__":
    unittest.main()''',
    new_tests + '''
if __name__ == "__main__":
    unittest.main()''',
)

with open("backend/tests/test_answer_followups.py", "w", encoding="utf-8") as f:
    f.write(content)
print("Tests added")
