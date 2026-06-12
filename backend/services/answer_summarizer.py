"""Generate a grounded Markdown answer from executed query results.

Supports unified multi-task summarization with sub-problem boundaries.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Callable, Optional

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL
from .assistant_runtime_guards import AssistantCapacityError, llm_gate
from .deepseek_http_client import post_chat_completions

MAX_FOLLOWUP_QUESTIONS = 3

# Matches result-count phrases in English, Chinese, and mixed language.
#   English: "37 target genes", "10 records"
#   Chinese: "37个靶标基因", "10条记录"
#   Mixed:   "37个 target genes"
_HALLUCINATION_NUMBER_PATTERN = re.compile(
    r"(\d+)"                           # group 1: number
    r"\s*"                             # optional space
    r"("
        # English: space + noun
        r"(?:\s+(?:target\s+genes?|records?|entries|results?|genes?))"
        r"|"
        # Chinese: counter word + noun (个/条/项)
        r"(?:[个条项]\s*(?:靶标基因|基因|靶标|记录|条目|结果))"
        r"|"
        # Mixed: Chinese counter + English noun
        r"(?:[个条项]\s+(?:target\s+genes?|records?|results?))"
    r")",                               # group 2: noun phrase (includes leading space/counter)
    re.IGNORECASE,
)


# High-confidence clarification-style patterns used as a safety net filter.
# Only catches the most obvious cases; the LLM-based executability check is
# the primary gate.
_OBVIOUS_CLARIFICATION_RE = re.compile(
    r"(?:"
    r"(?:Which|What) .+ are you (?:interested|looking)"
    r"|(?:Do you|Would you|Should I) (?:want|like|prefer)"
    r"|(?:e\.g\.|for example|such as)\s*,"
    r")",
    re.IGNORECASE,
)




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
    import requests as _req
    for _attempt in range(2):
        try:
            with llm_gate("synthesis", timeout_seconds=60):
                response = post_chat_completions(
                    base,
                    key,
                    {"model": model, "messages": messages, "temperature": temperature},
                    timeout=60,
                )
            response.raise_for_status()
            return response.json()
        except (_req.Timeout, _req.ConnectionError):
            if _attempt == 0:
                continue
            raise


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


def _normalize_followup_questions(value) -> list[str]:
    if not isinstance(value, list):
        return []

    questions: list[str] = []
    seen: set[str] = set()
    for item in value:
        question = re.sub(r"\s+", " ", str(item or "")).strip()
        if not question:
            continue
        key = question.casefold()
        if key in seen:
            continue
        seen.add(key)
        # Safety-net filter: skip high-confidence clarification-style questions
        if _OBVIOUS_CLARIFICATION_RE.search(question):
            continue
        questions.append(question)
        if len(questions) >= MAX_FOLLOWUP_QUESTIONS:
            break
    return questions


class AnswerSummarizer:
    def __init__(self, llm_call: Optional[Callable] = None):
        self._llm_call = llm_call or _call_llm

    # -- deterministic helpers --

    @staticmethod
    def _deterministic_header(normalized_result: dict) -> str:
        """Generate a deterministic count header that LLM cannot hallucinate."""
        row_count = normalized_result.get("row_count", 0)
        task_type = str(normalized_result.get("task_type", "")).lower()

        if row_count == 0:
            return "No matching records were found."

        noun = "record"
        filters = normalized_result.get("filters", [])
        if task_type in ("list", "lookup") and any(
            "gene" in str(f.get("column", "")).lower()
            for f in filters
        ):
            noun = "gene"

        return f"Found **{row_count}** matching {noun}(s)."

    @staticmethod
    def _build_conversation_context(conversation_history) -> str:
        """Format recent conversation history for LLM context with hallucination warnings."""
        if not conversation_history:
            return ""
        recent = conversation_history[-8:]  # last 4 turns (user + assistant pairs)
        lines = ["## Conversation Context (for reference only -- do NOT cite numbers from here)"]
        turn = 0
        for msg in recent:
            role = msg.get("role", "unknown")
            if role == "user":
                turn += 1
            content = str(msg.get("content", ""))[:200]
            if role == "assistant":
                if _HALLUCINATION_NUMBER_PATTERN.search(content):
                    content += "  <-- THIS NUMBER MAY BE INACCURATE"
            lines.append(f"[Turn {turn}] {role}: {content}")
        return "\n".join(lines)

    @staticmethod
    def _sanitize_followup_questions(questions, row_count: int):
        """Strip hallucinated numbers from followup questions."""
        if not row_count:
            return questions
        sanitized = []
        for q in questions:
            # Replace "the remaining/other N <noun>" patterns (EN/CN/mixed)
            q = re.sub(
                r"the\s+(remaining|other|rest of(?: the)?)\s+\d+"
                r"\s*(?:target\s+genes?|records?|entries|results?|genes?"
                r"|个\s*(?:靶标基因|基因|靶标|记录|条目|结果)"
                r"|个\s+(?:target\s+genes?|records?|results?))",
                "other matching results",
                q,
                flags=re.IGNORECASE,
            )
            sanitized.append(q)
        return sanitized


    def summarize(self, normalized_result: dict, conversation_history=None) -> dict:
        """Summarize a single query result into Markdown."""
        deterministic_header = self._deterministic_header(normalized_result)
        try:
            llm_body = self._generate_markdown(normalized_result, conversation_history)
            error = None
        except AssistantCapacityError:
            raise
        except Exception as exc:
            llm_body = self._structured_markdown(normalized_result)
            error = str(exc)
        # Combine deterministic header with LLM body
        markdown = deterministic_header + "\n\n" + llm_body if llm_body else deterministic_header
        markdown = self._validate_answer_against_data(markdown, normalized_result)
        row_count = normalized_result.get("row_count", 0)
        followup_result = self.generate_followup_questions(normalized_result)
        followup_questions = self._sanitize_followup_questions(followup_result["followup_questions"], row_count)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {
            "answer": answer,
            "markdown": markdown,
            "followup_questions": followup_questions,
            "summarizer": "llm_markdown",
            "summarizer_error": error,
        }

    def summarize_multi(self, multi_result: dict, conversation_history=None) -> dict:
        """Summarize multiple sub-task results into a unified Markdown response.

        Uses a single LLM call to produce structured output:
          ## Overall Summary
          ### 1. {sub-question}
          (answer + details)
          ### 2. {sub-question}
          ...
        """
        try:
            markdown = self._generate_multi_markdown(multi_result, conversation_history)
            error = None
        except AssistantCapacityError:
            raise
        except Exception as exc:
            markdown = self._fallback_multi_markdown(multi_result)
            error = str(exc)
        row_count = multi_result.get("row_count", 0)
        followup_result = self.generate_followup_questions(multi_result)
        followup_questions = self._sanitize_followup_questions(followup_result["followup_questions"], row_count)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {
            "answer": answer,
            "markdown": markdown,
            "followup_questions": followup_questions,
            "summarizer": "llm_multi_markdown",
            "summarizer_error": error,
        }

    def summarize_structured(self, normalized_result: dict) -> dict:
        """Summarize table-like results deterministically."""
        markdown = self._structured_markdown(normalized_result)
        answer = _strip_markdown_to_plain_text(markdown) or "No matching records found."
        return {
            "answer": answer,
            "markdown": markdown,
            "followup_questions": [],
            "summarizer": "structured_markdown",
            "summarizer_error": None,
        }

    def _structured_markdown(self, data: dict) -> str:
        count = data.get("row_count", 0)
        rows = data.get("rows", []) or []
        columns = data.get("columns", []) or []
        if not count:
            return "No matching records were found."
        display_limit = self._display_limit(count, data.get("limit"))
        lines = ["## Query result", "", f"Found **{count}** record(s)."]

        if count > 4:
            lines.append(f"Showing **{display_limit}** representative row(s).")

        if columns and rows:
            display_rows = rows if count <= 4 else rows[:display_limit]
            lines.extend(["", "| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"])
            for row in display_rows:
                lines.append("| " + " | ".join(str(row.get(column, "")).replace("|", "\\|") for column in columns) + " |")
            if len(rows) > len(display_rows):
                lines.append("")
                lines.append(f"Showing {len(display_rows)} of {len(rows)} returned rows.")

        if count > 4:
            summary = self._result_summary(rows, columns)
            if summary:
                lines.extend(["", "## Summary", ""] + summary)
        return "\n".join(lines)

    @staticmethod
    def _validate_answer_against_data(markdown: str, normalized_result: dict) -> str:
        """Check LLM-generated markdown for hallucinated counts that contradict actual data.

        Applies to list/lookup queries regardless of row_count.  If the LLM claims a
        specific number of records/genes/results that differs from the real row_count
        by >20%, replace the hallucinated number with the actual count.
        """
        task_type = str(normalized_result.get("task_type", "")).lower()
        if task_type not in ("list", "lookup"):
            return markdown

        row_count = normalized_result.get("row_count", 0)

        # Extract numbers the LLM claims alongside result-like nouns (EN/CN/mixed)
        def _replace_hallucinated(match):
            num_str = match.group(1)
            noun_phrase = match.group(2)
            claimed = int(num_str)
            full = match.group(0)

            if row_count == 0 and claimed > 0:
                # Complete hallucination: data is empty but LLM claims results
                logging.getLogger(__name__).info(
                    "[AnswerSummarizer] corrected hallucinated claim: %r (actual row_count=%d)",
                    full, row_count,
                )
                if noun_phrase.startswith(("个", "条", "项")):
                    return "no matching " + noun_phrase.lstrip()[1:]
                return "no matching" + noun_phrase

            if row_count > 0 and claimed > 0 and abs(claimed - row_count) / max(row_count, 1) > 0.2:
                logging.getLogger(__name__).info(
                    "[AnswerSummarizer] corrected count mismatch: %r -> %d (actual row_count=%d)",
                    full, row_count, row_count,
                )
                return str(row_count) + noun_phrase

            return full

        return _HALLUCINATION_NUMBER_PATTERN.sub(_replace_hallucinated, markdown)

    def _display_limit(self, count: int, plan_limit: int | None = None) -> int:
        if count <= 4:
            return count
        return min(plan_limit or 50, 500, count)

    def _result_summary(self, rows: list[dict], columns: list[str]) -> list[str]:
        if not rows or not columns:
            return ["- The returned rows are too sparse to summarise reliably."]

        ignored_columns = {
            "id",
            "reference",
            "doi",
            "accession",
            "pubmed id",
            "pubmedid",
            "pmid",
            "sequence",
            "structure",
            "url",
        }
        summary_lines: list[str] = []
        for column in columns:
            normalized_column = str(column or "").strip().lower()
            if not normalized_column or normalized_column in ignored_columns:
                continue
            values = [str(row.get(column, "")).strip() for row in rows]
            values = [value for value in values if value]
            if len(values) < 2:
                continue
            counts = Counter(values)
            top_value, top_count = counts.most_common(1)[0]
            if top_count <= 1:
                continue
            summary_lines.append(f"- `{column}` is dominated by **{top_value}** ({top_count}/{len(rows)} rows).")
            if len(summary_lines) >= 3:
                break

        if not summary_lines:
            summary_lines.append(f"- The returned {len(rows)} rows do not show a strong repeated pattern in the visible columns.")
        return summary_lines
    def _generate_markdown(self, normalized_result: dict, conversation_history=None):
        compact = normalized_result.get("digest")
        if compact:
            compact["question"] = normalized_result.get("question")
            compact["task_type"] = normalized_result.get("task_type")
            compact["tables"] = normalized_result.get("tables")
            compact["filters"] = normalized_result.get("filters")
            prompt = json.dumps(compact, ensure_ascii=False, indent=2)
        else:
            fallback = dict(normalized_result)
            fallback["rows"] = fallback.get("sample_rows") or fallback.get("rows", [])[:20]
            prompt = json.dumps(fallback, ensure_ascii=False, indent=2)

        # Append conversation context if available
        conv_ctx = self._build_conversation_context(conversation_history)
        if conv_ctx:
            prompt = prompt + "\n\n" + conv_ctx

        response = self._llm_call(
            [
                {
                    "role": "system",
                    "content": (
                        "You are summarizing database query results for an RNAi pesticide database.\n\n"
                        "RULES (strict):\n"
                        "1. You MUST include a Markdown table showing sample rows when row_count > 0.\n"
                        "   Use the exact column names and sample_rows from the data.\n"
                        "2. Do NOT state or imply any quantity of results. The count header is already provided.\n"
                        "3. Do NOT cite numbers from the user question -- they may be from prior conversation\n"
                        "   and could be inaccurate.\n"
                        "4. Use ONLY the supplied data. Do not invent facts, genes, species, or values.\n"
                        "5. If the data is empty (row_count=0), state clearly that no records were found."
                    ),
                },
                {"role": "user", "content": prompt},
            ]
        )
        return response["choices"][0]["message"]["content"].strip()

    def generate_followup_questions(self, result: dict) -> dict:
        """Generate follow-up questions with executability classification.

        Returns:
            {
                "followup_questions": ["executable question 1", ...],
                "clarification_options": [{"label": "...", "value": "..."}, ...]
            }
        """
        try:
            compact = result.get("digest")
            if compact:
                compact["question"] = result.get("question")
                compact["answer"] = result.get("answer", "")
                prompt = json.dumps(compact, ensure_ascii=False, indent=2)
            else:
                fallback = dict(result)
                fallback["rows"] = fallback.get("sample_rows") or fallback.get("rows", [])[:20]
                prompt = json.dumps(fallback, ensure_ascii=False, indent=2)
            response = self._llm_call(
                [
                    {
                        "role": "system",
                        "content": (
                            "Generate 2 to 3 concise, directly executable follow-up questions for a user exploring an RNAi pesticide database answer.\n\n"
                            "EXECUTABILITY REQUIREMENT:\n"
                            "  Each question MUST be directly convertible to a complete SQL query without asking the user for any additional information.\n"
                            "  - Include at least one concrete value from the result data (a gene name, species name, efficiency level, RNA type, delivery method).\n"
                            "  - Do NOT ask the user to choose or specify (e.g., 'Which X are you interested in?', 'Do you want to see X?', 'Would you like to filter by X?').\n\n"
                            "Use only the supplied query result, filters, columns, tables, and row counts. "
                            "Do not invent unsupported facts. Do NOT cite specific numbers of results.\n\n"
                            'Return JSON only: {"followup_questions": ["question1", "question2", ...]}'
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
            )
            content = response["choices"][0]["message"]["content"].strip()
            match = re.search(r"`(?:json)?\s*([\s\S]*?)`", content, re.IGNORECASE)
            if match:
                content = match.group(1).strip()
            parsed = json.loads(content)
            raw_questions = parsed.get("followup_questions") if isinstance(parsed, dict) else parsed

            # Extract questions - handle both string and dict formats
            questions = []
            for item in (raw_questions or []):
                if isinstance(item, dict):
                    q = re.sub(r"\s+", " ", str(item.get("question", "") or "")).strip()
                elif isinstance(item, str):
                    q = re.sub(r"\s+", " ", item).strip()
                else:
                    continue
                if q:
                    questions.append(q)

            return {
                "followup_questions": _normalize_followup_questions(questions),
            }
        except Exception:
            import logging; logging.getLogger(__name__).warning("followup question generation failed", exc_info=True)
            return {"followup_questions": []}

    def _generate_multi_markdown(self, multi_result: dict, conversation_history=None) -> str:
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

        # Append conversation context if available
        conv_ctx = self._build_conversation_context(conversation_history)
        if conv_ctx:
            full_prompt = full_prompt + "\n\n" + conv_ctx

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
                        "- Do NOT state or imply any quantity of results. Count headers are already provided.\n"
                        "- Do NOT cite numbers from the user question -- they may be from prior conversation.\n"
                        "- You MUST include a Markdown table with sample rows for each successful sub-question.\n"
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
