"""Generate a grounded Markdown answer from executed query results."""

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
        try:
            markdown = self._generate_markdown(normalized_result)
            error = None
        except Exception as exc:
            markdown = self._fallback_markdown(normalized_result)
            error = str(exc)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {"answer": answer, "markdown": markdown, "summarizer": "llm_markdown", "summarizer_error": error}

    def _generate_markdown(self, normalized_result: dict):
        prompt = json.dumps(normalized_result, ensure_ascii=False, indent=2)
        response = self._llm_call(
            [
                {"role": "system", "content": "Write a concise Markdown answer using only the supplied query result. Do not invent facts."},
                {"role": "user", "content": prompt},
            ]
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
            lines.extend(["", "| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"])
            for row in rows:
                lines.append("| " + " | ".join(str(row.get(column, "")).replace("|", "\\|") for column in columns) + " |")
        return "\n".join(lines)
