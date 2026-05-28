"""Build frontend-facing responses grounded in tool results.

Supports unified multi-task response synthesis via answer summarizer.
"""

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
            task_type = str(plan.get("task_type", "")).lower()
            if task_type in {"list", "rank", "distribution", "compare", "lookup"}:
                summary = self._summarizer.summarize_structured(normalized)
            else:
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
                "metadata": {
                    "row_count": tool_result.row_count,
                    "tables": plan.get("tables", []),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                },
                "sources": [],
            }
        if tool_result.tool == "open_table":
            return {
                "intent": "ui_route",
                "mode": "ui_route",
                "content": f"```json\n{json.dumps(tool_result.extra.get('routes', []), ensure_ascii=False)}\n```",
                "route_intents": tool_result.extra.get("routes", []),
                "sources": [],
            }
        if tool_result.tool == "answer":
            text = tool_result.extra.get("text", "")
            return {
                "intent": "chat_qa",
                "mode": "chat_qa",
                "content": text,
                "markdown": text,
                "sources": tool_result.extra.get("domain_concepts", []),
            }
        message = tool_result.extra.get("message", "请补充必要信息后继续。")
        return {
            "intent": "chat_qa",
            "mode": "clarify",
            "content": message,
            "markdown": message,
            "sources": [],
            "clarification_needed": True,
        }

    def synthesize_multi(self, multi_result: dict) -> dict:
        """Synthesize a unified response from multiple sub-task results.

        Args:
            multi_result: Output from ResultNormalizer.normalize_multi()
        """
        if not multi_result.get("multi_task"):
            # Fallback: treat as single result
            return {
                "intent": "answer",
                "mode": "answer",
                "content": "No multi-task results to synthesize.",
                "markdown": "",
                "sources": [],
            }

        sub_results = multi_result.get("sub_results", [])

        if not sub_results:
            return {
                "intent": "chat_qa",
                "mode": "chat_qa",
                "content": "No results were generated.",
                "sources": [],
            }

        # If only one sub-result succeeded, return it directly
        success_results = [r for r in sub_results if r.get("status") != "failed"]
        if len(success_results) == 1 and len(sub_results) == 1:
            summary = self._summarizer.summarize(success_results[0])
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "data": {
                    "columns": success_results[0].get("columns", []),
                    "rows": success_results[0].get("rows", []),
                },
                "metadata": {
                    "row_count": success_results[0].get("row_count", 0),
                    "multi_task": True,
                    "subtask_count": len(sub_results),
                    "summarizer": summary["summarizer"],
                },
                "sources": [],
            }

        # Unified multi-task summarization
        try:
            summary = self._summarizer.summarize_multi(multi_result)
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "data": {
                    "columns": multi_result.get("columns", []),
                    "rows": multi_result.get("rows", []),
                },
                "metadata": {
                    "row_count": multi_result.get("row_count", 0),
                    "multi_task": True,
                    "subtask_count": multi_result.get("subtask_count", 0),
                    "success_count": multi_result.get("success_count", 0),
                    "failed_count": multi_result.get("failed_count", 0),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                },
                "sources": [],
            }
        except Exception:
            # Fallback: return all sub-results as markdown
            return self._fallback_multi_markdown(sub_results)

    def _fallback_multi_markdown(self, sub_results: list[dict]) -> dict:
        """Generate a simple markdown fallback for multi-task results."""
        parts = []
        for i, sr in enumerate(sub_results):
            question = sr.get("question", f"Sub-question {i + 1}")
            if sr.get("status") == "failed":
                parts.append(f"### {i + 1}. {question}\n\n*Error: {sr.get('error', 'Unknown error')}*\n")
            else:
                count = sr.get("row_count", 0)
                parts.append(f"### {i + 1}. {question}\n\nFound **{count}** record(s).\n")

        markdown = "\n".join(parts)
        return {
            "intent": "answer",
            "mode": "answer",
            "answer": markdown,
            "content": markdown,
            "markdown": markdown,
            "sources": [],
        }
