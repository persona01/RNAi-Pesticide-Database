"""Build frontend-facing responses grounded in tool results."""

import json

from .answer_summarizer import AnswerSummarizer
from .result_normalizer import ResultNormalizer


class ResponseSynthesizer:
    def __init__(self):
        self._normalizer = ResultNormalizer()
        self._summarizer = AnswerSummarizer()

    def synthesize(self, plan: dict, tool_result, original_query: str = ""):
        if tool_result.tool == "sql_query":
            normalized = self._normalizer.normalize(original_query, plan, tool_result)
            summary = self._summarizer.summarize(normalized)
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "sql_query": tool_result.extra.get("generated_sql", ""),
                "sql_result": tool_result.to_dict(),
                "data": {"columns": tool_result.columns, "rows": tool_result.rows},
                "metadata": {"row_count": tool_result.row_count, "tables": plan.get("tables", []), "summarizer": summary["summarizer"], "summarizer_error": summary["summarizer_error"]},
                "sources": [],
            }
        if tool_result.tool == "open_table":
            return {"intent": "ui_route", "mode": "ui_route", "content": f"```json\n{json.dumps(tool_result.extra.get('routes', []), ensure_ascii=False)}\n```", "route_intents": tool_result.extra.get("routes", []), "sources": []}
        if tool_result.tool == "answer":
            text = tool_result.extra.get("text", "")
            return {"intent": "chat_qa", "mode": "chat_qa", "content": text, "markdown": text, "sources": tool_result.extra.get("domain_concepts", [])}
        message = tool_result.extra.get("message", "Could you clarify your request?")
        return {"intent": "chat_qa", "mode": "clarify", "content": message, "markdown": message, "sources": [], "clarification_needed": True}
