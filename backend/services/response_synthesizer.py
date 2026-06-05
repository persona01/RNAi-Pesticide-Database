# -*- coding: utf-8 -*-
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


DISPLAY_SAFETY_CAP = 500


class ResponseSynthesizer:
    def __init__(self):
        self._normalizer = ResultNormalizer()
        self._summarizer = AnswerSummarizer()
        self._focus_builder = SearchableFocusBuilder()
        self._error_recovery = ErrorRecoveryAdvisor()

    @staticmethod
    def _display_limit(row_count: int, plan_limit: int | None = None) -> int:
        if row_count <= 4:
            return row_count
        cap = min(plan_limit or 50, DISPLAY_SAFETY_CAP)
        return min(cap, row_count)

    @staticmethod
    def _query_answer_mode(plan: dict) -> str:
        return "sql_result"  # Always sql_result; task_type branching removed (dead code)

    def synthesize(self, plan: dict, tool_result, original_query: str = "", conversation_history=None):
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
                import logging; logging.getLogger(__name__).warning("execution failed recovery", exc_info=True)
                return busy_response(original_query, metadata={"error_source": "execution_failed_recovery"})
        if tool_result.tool == "sql_query":
            normalized = self._normalizer.normalize(original_query, plan, tool_result)
            searchable_focus = self._focus_builder.build(plan, original_query)
            summary = self._summarizer.summarize_structured(normalized)
            row_count = tool_result.row_count
            plan_limit = plan.get("limit")
            display_limit = self._display_limit(row_count, plan_limit)
            memory_warning = None
            if tool_result.warnings:
                memory_warnings = [w for w in tool_result.warnings if "memory" in w.lower()]
                if memory_warnings:
                    memory_warning = memory_warnings[0]
            return {
                "intent": "answer",
                "mode": "sql_result",
                "answer": summary["answer"],
                "content": summary["answer"],
                "markdown": summary["markdown"],
                "followup_questions": summary.get("followup_questions", []),
                "sql_query": tool_result.extra.get("generated_sql", ""),
                "sql_result": {**tool_result.to_dict(), "rows": tool_result.rows[:display_limit]},
                "data": {"columns": tool_result.columns, "rows": tool_result.rows[:display_limit]},
                "searchable_focus": searchable_focus,
                "metadata": {
                    "row_count": row_count,
                    "total_row_count": row_count,
                    "display_limit": display_limit,
                    "truncated": row_count > display_limit,
                    "answer_mode": self._query_answer_mode(plan),
                    "tables": plan.get("tables", []),
                    "searchable_focus_count": len(searchable_focus),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                    "summary_llm": "skipped",
                    "followup_policy": "skipped",
                    "followup_llm": "skipped",
                    **({"memory_warning": memory_warning} if memory_warning else {}),
                },
                "sources": [],
            }
        if tool_result.tool == "open_table":
            return {
                "intent": "ui_route",
                "mode": "ui_route",
                "content": f"`json\n{json.dumps(tool_result.extra.get('routes', []), ensure_ascii=False)}\n`",
                "route_intents": tool_result.extra.get("routes", []),
                "sources": [],
            }
        if tool_result.tool == "answer":
            text = tool_result.extra.get("text", "")
            followup_result = self._summarizer.generate_followup_questions(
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
                "followup_questions": followup_result.get("followup_questions", []),
                "sources": tool_result.extra.get("domain_concepts", []),
                "metadata": {"answer_mode": "concept_answer"},
            }
        if tool_result.tool == "clarify":
            message = tool_result.extra.get("message", "")
            return {
                "intent": "chat_qa",
                "mode": "clarify",
                "content": message,
                "markdown": message,
                "sources": [],
                "metadata": {"answer_mode": "clarify"},
            }
        return busy_response(original_query, metadata={"error_source": "unknown_tool"})

    def synthesize_multi(self, multi_result: dict, conversation_history=None) -> dict:
        sub_results = multi_result.get("sub_results", [])
        success_results = [sr for sr in sub_results if sr.get("status") not in {"failed", "postprocess"}]

        if len(success_results) == 1:
            sr = success_results[0]
            searchable_focus = self._merge_searchable_focus(sub_results)
            summary = self._summarizer.summarize_structured(sr.get("normalized", sr))
            row_count = sr.get("row_count", 0)
            display_limit = self._display_limit(row_count, sr.get("limit"))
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
                    "rows": success_results[0].get("rows", [])[:display_limit],
                },
                "metadata": {
                    "row_count": row_count,
                    "display_limit": display_limit,
                    "truncated": row_count > display_limit,
                    "answer_mode": "sql_result",
                    "multi_task": True,
                    "subtask_count": len(sub_results),
                    "tables": success_results[0].get("tables", []),
                    "searchable_focus_count": len(searchable_focus),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                    "summary_llm": "skipped",
                    "followup_policy": "skipped",
                    "followup_llm": "skipped",
                },
                "sources": [],
            }

        try:
            searchable_focus = self._merge_searchable_focus(sub_results)
            summary = self._summarizer.summarize_multi(multi_result, conversation_history=conversation_history)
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
            import logging; logging.getLogger(__name__).warning("multi-task synthesize failed", exc_info=True)
            return self._fallback_multi_markdown(sub_results)

    def _merge_searchable_focus(self, sub_results: list[dict]) -> list[dict]:
        merged: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for result in sub_results:
            focus_items = result.get("searchable_focus")
            if focus_items is None:
                focus_items = self._focus_builder.build(result, result.get("question", ""))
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
