"""Build frontend-facing responses grounded in tool results.

Supports unified multi-task response synthesis via answer summarizer.
"""

import json

from .answer_summarizer import AnswerSummarizer
from .error_recovery_advisor import (
    ErrorRecoveryAdvisor,
    build_database_context,
    busy_response,
    correction_response,
)
from .result_normalizer import ResultNormalizer
from .searchable_focus import SearchableFocusBuilder


class ResponseSynthesizer:
    def __init__(self):
        self._normalizer = ResultNormalizer()
        self._summarizer = AnswerSummarizer()
        self._focus_builder = SearchableFocusBuilder()
        self._error_recovery = ErrorRecoveryAdvisor()

    @staticmethod
    def _display_limit(row_count: int) -> int:
        if row_count <= 4:
            return row_count
        return min(10, row_count)

    @staticmethod
    def _query_answer_mode(plan: dict) -> str:
        task_type = str(plan.get("task_type", "")).lower()
        if task_type in {"list", "rank", "distribution", "compare", "lookup", "count"}:
            return "sql_result"
        return "sql_result"

    def synthesize(self, plan: dict, tool_result, original_query: str = ""):
        if tool_result is None or not getattr(tool_result, "tool", None):
            try:
                database_context = build_database_context(plan=plan)
                result = self._error_recovery.suggest_query_corrections(
                    original_query,
                    "execution_failed",
                    "Executor returned no tool result.",
                    database_context,
                )
                return correction_response(
                    original_query,
                    "execution_failed",
                    result.candidates,
                    metadata={"task_type": plan.get("task_type", ""), "tool": plan.get("tool", "")},
                )
            except Exception:
                return busy_response(original_query, metadata={"error_source": "execution_failed_recovery"})
        if tool_result.tool == "sql_query":
            normalized = self._normalizer.normalize(original_query, plan, tool_result)
            searchable_focus = self._focus_builder.build(plan)
            task_type = str(plan.get("task_type", "")).lower()
            if task_type in {"list", "rank", "distribution", "compare", "lookup"}:
                summary = self._summarizer.summarize_structured(normalized)
            else:
                summary = self._summarizer.summarize(normalized)
            row_count = tool_result.row_count
            query_limit = normalized.get("query_limit")
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "followup_questions": summary.get("followup_questions", []),
                "sql_query": tool_result.extra.get("generated_sql", ""),
                "sql_result": tool_result.to_dict(),
                "data": {"columns": tool_result.columns, "rows": tool_result.rows},
                "searchable_focus": searchable_focus,
                "metadata": {
                    "row_count": row_count,
                    "display_limit": self._display_limit(row_count),
                    "query_limit": query_limit,
                    "truncated": bool(normalized.get("truncated")),
                    "answer_mode": self._query_answer_mode(plan),
                    "tables": plan.get("tables", []),
                    "searchable_focus_count": len(searchable_focus),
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
            followup_questions = self._summarizer.generate_followup_questions(
                {
                    "question": original_query,
                    "answer": text,
                    "tool": "answer",
                    "domain_concepts": tool_result.extra.get("domain_concepts", []),
                }
            )
            return {
                "intent": "chat_qa",
                "mode": "chat_qa",
                "content": text,
                "markdown": text,
                "followup_questions": followup_questions,
                "sources": tool_result.extra.get("domain_concepts", []),
                "metadata": {"answer_mode": "concept_answer"},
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
            followup_questions = self._summarizer.generate_followup_questions(multi_result)
            # Fallback: treat as single result
            return {
                "intent": "answer",
                "mode": "answer",
                "content": "No multi-task results to synthesize.",
                "markdown": "",
                "followup_questions": followup_questions,
                "sources": [],
            }

        sub_results = multi_result.get("sub_results", [])

        if not sub_results:
            followup_questions = self._summarizer.generate_followup_questions(multi_result)
            return {
                "intent": "chat_qa",
                "mode": "chat_qa",
                "content": "No results were generated.",
                "followup_questions": followup_questions,
                "sources": [],
            }

        # If only one sub-result succeeded, return it directly
        success_results = [r for r in sub_results if r.get("status") != "failed"]
        if len(success_results) == 1 and len(sub_results) == 1:
            searchable_focus = self._merge_searchable_focus(sub_results)
            summary = self._summarizer.summarize(success_results[0])
            row_count = success_results[0].get("row_count", 0)
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "followup_questions": summary.get("followup_questions", []),
                "searchable_focus": searchable_focus,
                "data": {
                    "columns": success_results[0].get("columns", []),
                    "rows": success_results[0].get("rows", []),
                },
                "metadata": {
                    "row_count": row_count,
                    "display_limit": self._display_limit(row_count),
                    "query_limit": success_results[0].get("query_limit"),
                    "truncated": bool(success_results[0].get("truncated")),
                    "answer_mode": "sql_result",
                    "multi_task": True,
                    "subtask_count": len(sub_results),
                    "tables": success_results[0].get("tables", []),
                    "searchable_focus_count": len(searchable_focus),
                    "summarizer": summary["summarizer"],
                },
                "sources": [],
            }

        # Unified multi-task summarization
        try:
            searchable_focus = self._merge_searchable_focus(sub_results)
            summary = self._summarizer.summarize_multi(multi_result)
            row_count = multi_result.get("row_count", 0)
            return {
                "intent": "answer",
                "mode": "answer",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "followup_questions": summary.get("followup_questions", []),
                "searchable_focus": searchable_focus,
                "data": {
                    "columns": multi_result.get("columns", []),
                    "rows": multi_result.get("rows", []),
                },
                "metadata": {
                    "row_count": row_count,
                    "display_limit": self._display_limit(row_count),
                    "query_limit": multi_result.get("query_limit"),
                    "truncated": False,
                    "answer_mode": "multi_sql_result",
                    "multi_task": True,
                    "subtask_count": multi_result.get("subtask_count", 0),
                    "success_count": multi_result.get("success_count", 0),
                    "failed_count": multi_result.get("failed_count", 0),
                    "tables": self._merge_tables(sub_results),
                    "searchable_focus_count": len(searchable_focus),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                },
                "sources": [],
            }
        except Exception:
            # Fallback: return all sub-results as markdown
            return self._fallback_multi_markdown(sub_results)

    def _merge_searchable_focus(self, sub_results: list[dict]) -> list[dict]:
        merged: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for result in sub_results:
            focus_items = result.get("searchable_focus")
            if focus_items is None:
                focus_items = self._focus_builder.build(result)
            if not isinstance(focus_items, list):
                continue
            for item in focus_items:
                if not isinstance(item, dict):
                    continue
                key = (str(item.get("column") or ""), str(item.get("value") or ""))
                if key in seen:
                    continue
                seen.add(key)
                merged.append(item)
        return merged

    def _merge_tables(self, sub_results: list[dict]) -> list[str]:
        tables: list[str] = []
        for result in sub_results:
            for table in result.get("tables", []) or []:
                if table not in tables:
                    tables.append(table)
        return tables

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
