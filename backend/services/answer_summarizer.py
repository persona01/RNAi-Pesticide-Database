"""Generate a grounded Markdown answer from executed query results.

Supports unified multi-task summarization with sub-problem boundaries.
"""

from __future__ import annotations

import json
import re
from typing import Callable, Optional

import requests
from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL


def _api_config():
    return (
        DEEPSEEK_API_KEY,
        DEEPSEEK_API_BASE,
        DEEPSEEK_MODEL,
    )


def _call_llm(messages, temperature=0.2):
    key, base, model = _api_config()
    if not key:
        raise ValueError("API Key not configured.")
    response = requests.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages, "temperature": temperature},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def _strip_markdown_to_plain_text(markdown: str) -> str:
    text = markdown or ""
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", text)
    text = re.sub(r"^\s*\|.*\|\s*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class AnswerSummarizer:
    def __init__(self, llm_call: Optional[Callable] = None):
        self._llm_call = llm_call or _call_llm

    def summarize(self, normalized_result: dict) -> dict:
        """Summarize a single query result into Markdown."""
        try:
            markdown = self._generate_markdown(normalized_result)
            error = None
        except Exception as exc:
            markdown = self._fallback_markdown(normalized_result)
            error = str(exc)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {"answer": answer, "markdown": markdown, "summarizer": "llm_markdown", "summarizer_error": error}

    def summarize_multi(self, multi_result: dict) -> dict:
        """Summarize multiple sub-task results into a unified Markdown response.

        Uses a single LLM call to produce structured output:
          ## Overall Summary
          ### 1. {sub-question}
          (answer + details)
          ### 2. {sub-question}
          ...
        """
        try:
            markdown = self._generate_multi_markdown(multi_result)
            error = None
        except Exception as exc:
            markdown = self._fallback_multi_markdown(multi_result)
            error = str(exc)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {"answer": answer, "markdown": markdown, "summarizer": "llm_multi_markdown", "summarizer_error": error}

    def summarize_structured(self, normalized_result: dict) -> dict:
        """Summarize table-like results deterministically."""
        markdown = self._structured_markdown(normalized_result)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {"answer": answer, "markdown": markdown, "summarizer": "structured_markdown", "summarizer_error": None}

    def _structured_markdown(self, data: dict) -> str:
        count = data.get("row_count", 0)
        rows = data.get("rows", []) or []
        columns = data.get("columns", []) or []
        task_type = str(data.get("task_type", "")).lower()
        limit = data.get("limit")
        if not count:
            return "No matching records were found."
        lines = ["## Query result", "", f"Found **{count}** record(s)."]
        if limit and count >= int(limit):
            lines.append(f"Showing up to **{limit}** rows from the current query.")
        if task_type:
            lines.append(f"Query type: `{task_type}`.")
        if columns and rows:
            display_rows = rows if len(rows) <= 50 else rows[:50]
            lines.extend(["", "| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"] )
            for row in display_rows:
                lines.append("| " + " | ".join(str(row.get(column, "")).replace("|", "\\|") for column in columns) + " |")
            if len(rows) > len(display_rows):
                lines.append("")
                lines.append(f"Showing {len(display_rows)} of {len(rows)} returned rows.")
        return "\n".join(lines)
    def _generate_markdown(self, normalized_result: dict):
        prompt = json.dumps(normalized_result, ensure_ascii=False, indent=2)
        response = self._llm_call(
            [
                {
                    "role": "system",
                    "content": (
                        "Write a concise Markdown answer using only the supplied query result. "
                        "Do not invent facts."
                    ),
                },
                {"role": "user", "content": prompt},
            ]
        )
        return response["choices"][0]["message"]["content"].strip()

    def _generate_multi_markdown(self, multi_result: dict) -> str:
        """Generate unified multi-task Markdown via a single LLM call."""
        sub_results = multi_result.get("sub_results", [])

        # Build a clean prompt with per-subtask structured data
        prompt_parts = []
        for i, sr in enumerate(sub_results):
            if sr.get("status") == "failed":
                prompt_parts.append(
                    f"Sub-question {i + 1}: {sr.get('question', 'N/A')}\n"
                    f"Status: FAILED\n"
                    f"Error: {sr.get('error', 'Unknown error')}"
                )
            elif sr.get("status") == "postprocess":
                prompt_parts.append(
                    f"Sub-question {i + 1}: {sr.get('question', 'N/A')}\n"
                    "Status: POSTPROCESS\n"
                    "Instruction: Answer using only the successful grounded results above."
                )
            else:
                rows_sample = sr.get("sample_rows", [])[:3]
                prompt_parts.append(
                    f"Sub-question {i + 1}: {sr.get('question', 'N/A')}\n"
                    f"Status: SUCCESS\n"
                    f"Row count: {sr.get('row_count', 0)}\n"
                    f"Columns: {json.dumps(sr.get('columns', []))}\n"
                    f"Sample rows: {json.dumps(rows_sample, ensure_ascii=False)}"
                )

        full_prompt = "\n\n---\n\n".join(prompt_parts)

        response = self._llm_call(
            [
                {
                    "role": "system",
                    "content": (
                        "You are summarizing results from multiple sub-questions of a single user message. "
                        "Produce one Markdown response only.\n\n"
                        "Required structure:\n"
                        "1. Start with `## Overall Summary`.\n"
                        "2. Provide a short summary of the combined outcome.\n"
                        "3. Then write one section per sub-question, in the original order.\n"
                        "4. Each section must use the original sub-question wording, lightly compressed if needed, as its heading.\n"
                        "5. Inside each section, give the direct answer first, then details.\n\n"
                        "Critical rules:\n"
                        "- Keep sub-questions in their original order and preserve boundaries.\n"
                        "- Do not merge, reorder, or drop sub-questions.\n"
                        "- Use grounded data only for factual statements.\n"
                        "- If a sub-question failed, say so clearly inside that same section and keep the failure explanation there.\n"
                        "- You may add speculative notes only when clearly labeled as uncertain or unverified.\n"
                        "- Only add limitation notes when there are actual failures or uncertainties.\n"
                        "- Use proper Markdown formatting, including tables and lists when helpful."
                    ),
                },
                {"role": "user", "content": full_prompt},
            ],
            temperature=0.2,
        )
        return response["choices"][0]["message"]["content"].strip()

    def _fallback_markdown(self, data: dict):
        count = data.get("row_count", 0)
        if not count:
            return "No matching records were found."
        lines = [f"## Query result", "", f"Found **{count}** record(s)."]
        columns = data.get("columns", [])
        rows = data.get("rows", [])[:8]
        if columns and rows:
            lines.extend(
                [
                    "",
                    "| " + " | ".join(columns) + " |",
                    "| " + " | ".join(["---"] * len(columns)) + " |",
                ]
            )
            for row in rows:
                lines.append(
                    "| "
                    + " | ".join(
                        str(row.get(column, "")).replace("|", "\\|") for column in columns
                    )
                    + " |"
                )
        return "\n".join(lines)

    def _fallback_multi_markdown(self, multi_result: dict) -> str:
        """Generate a simple markdown fallback for multi-task results."""
        sub_results = multi_result.get("sub_results", [])
        if not sub_results:
            return "No results were generated."

        parts = ["## Overall Summary", "", "One or more sub-questions could not be summarized by the LLM."]
        for i, sr in enumerate(sub_results):
            question = sr.get("question", f"Sub-question {i + 1}")
            if sr.get("status") == "failed":
                parts.append(f"\n## {question}\n\n**Direct answer:** Unable to process this sub-question.\n\n*Error: {sr.get('error', 'Unknown error')}*\n")
            elif sr.get("status") == "postprocess":
                parts.append(
                    f"\n## {question}\n\n"
                    "**Direct answer:** This analysis requires synthesis from the preceding grounded results.\n"
                )
            else:
                count = sr.get("row_count", 0)
                parts.append(f"\n## {question}\n\n**Direct answer:** Found **{count}** record(s).\n")

                columns = sr.get("columns", [])
                rows = (sr.get("rows") or [])[:5]
                if columns and rows:
                    parts.append("| " + " | ".join(columns) + " |")
                    parts.append("| " + " | ".join(["---"] * len(columns)) + " |")
                    for row in rows:
                        parts.append(
                            "| "
                            + " | ".join(
                                str(row.get(col, "")).replace("|", "\\|") for col in columns
                            )
                            + " |"
                        )
                    parts.append("")

        return "\n".join(parts)
