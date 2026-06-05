"""Detect and decompose multi-task natural-language queries.

The decomposer follows a rule-first gate:
  1. decide whether the input likely contains multiple tasks
  2. if yes, split into sub-questions
  3. if the split is ambiguous, fall back to a single LLM call

Dependency types:
  independent
  shared_scope
  result_dependent
  clarification_dependent
  postprocess_dependent
  comparison_dependent
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum

from .deepseek_http_client import post_chat_completions


class DependencyType(str, Enum):
    INDEPENDENT = "independent"
    SHARED_SCOPE = "shared_scope"
    RESULT_DEPENDENT = "result_dependent"
    CLARIFICATION_DEPENDENT = "clarification_dependent"
    POSTPROCESS_DEPENDENT = "postprocess_dependent"
    COMPARISON_DEPENDENT = "comparison_dependent"


@dataclass
class SubQuestion:
    """A single sub-question extracted from a multi-task query."""

    index: int
    text: str
    dependency: DependencyType = DependencyType.INDEPENDENT
    depends_on_indices: list[int] = field(default_factory=list)
    original_order: int = 0


_QUESTION_MARK_RE = re.compile(r"[?？]")
_NUMBERED_LIST_RE = re.compile(r"(?:^|\n)\s*(?:\d+[\.\)、]|[(（]\d+[)）])")
_CONNECTOR_TOKENS = (
    " and also ",
    " and then ",
    " and ",
    " also ",
    " additionally ",
    " furthermore ",
    " moreover ",
    " then ",
    " next ",
    "并且",
    "以及",
    "另外",
    "同时",
    "然后",
    "再",
    "顺便",
    "而且",
    "还有",
    "并",
    "和",
)

_COUNT_MARKERS = ("how many", "count", "number of", "total", "entries", "records", "rows", "多少", "总数", "计数")
_LIST_MARKERS = ("list", "show", "display", "find", "search", "get", "retrieve", "有哪些", "列出", "显示", "查找")
_DISTRIBUTION_MARKERS = ("distribution", "breakdown", "group by", "分布", "分组", "分类", "占比")
_RANK_MARKERS = ("rank", "top", "most", "least", "highest", "lowest", "best", "排名", "最", "前")
_COMPARE_MARKERS = ("compare", "versus", "vs", "difference", "contrast", "比较", "对比", "差异")
_LOOKUP_MARKERS = ("what is", "define", "explain", "describe", "definition", "是什么", "定义", "解释", "说明")
_NAVIGATE_MARKERS = ("open", "navigate", "go to", "show me the page", "pull up", "打开", "跳转", "页面", "表格")
_SINGLE_TASK_HINTS = ("高效靶基因", "high efficiency", "target gene", "target pest", "efficiency", "within", "among")
_SCHEMA_FILTER_COLUMNS = (
    "target pest",
    "target gene",
    "rna type",
    "knockdown efficiency",
    "rnai efficiency on phenotype",
    "pest developmental stage",
    "rna length",
    "gc content",
    "application method",
    "delivery material",
    "vector",
    "microbe category",
    "relative mrna level",
    "transgenic site",
)


_GROUNDED_MARKERS = _COUNT_MARKERS + _LIST_MARKERS + _DISTRIBUTION_MARKERS + _RANK_MARKERS + _COMPARE_MARKERS


def classify_sub_question(text: str) -> str:
    """Classify a sub-question as 'grounded' (needs SQL) or 'conceptual' (LLM reasoning).

    Grounded questions match database-oriented markers (count, list, distribution,
    rank, compare).  Everything else is conceptual (explain, define, summarize).
    """
    if _contains_any(text, _GROUNDED_MARKERS):
        return "grounded"
    return "conceptual"



def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(marker in lowered or marker in text for marker in markers)


def _count_question_marks(query: str) -> int:
    clean = re.sub(r"```[\s\S]*?```", "", query)
    return len(_QUESTION_MARK_RE.findall(clean))


def _has_numbered_list(query: str) -> bool:
    return bool(_NUMBERED_LIST_RE.search(query))


def _has_connector(query: str) -> bool:
    lowered = f" {query.lower()} "
    return any(token in lowered or token in query for token in _CONNECTOR_TOKENS)


def _result_shape_count(query: str) -> int:
    shapes = 0
    for markers in (
        _COUNT_MARKERS,
        _LIST_MARKERS,
        _DISTRIBUTION_MARKERS,
        _RANK_MARKERS,
        _COMPARE_MARKERS,
        _LOOKUP_MARKERS,
        _NAVIGATE_MARKERS,
    ):
        if _contains_any(query, markers):
            shapes += 1
    return shapes


def _is_single_task(query: str) -> bool:
    """Return True if the query is very likely a compound single task."""
    lowered = query.lower()
    if any(marker in lowered for marker in ("do not explain", "don't explain", "do not describe", "don't describe")):
        return True
    if _looks_like_schema_filter_conjunction(lowered):
        return True
    return any(hint in lowered for hint in _SINGLE_TASK_HINTS) and any(
        marker in lowered for marker in (" in ", " among ", " within ", " of ")
    )


def _looks_like_schema_filter_conjunction(lowered_query: str) -> bool:
    if " and " not in lowered_query:
        return False
    column_hits = sum(1 for column in _SCHEMA_FILTER_COLUMNS if column in lowered_query)
    table_hits = sum(1 for table in ("sigs", "higs", "migs", "vigs", "others") if table in lowered_query)
    if column_hits >= 1 and table_hits >= 2 and " across " in lowered_query:
        return True
    if column_hits < 2:
        return False
    return any(
        marker in lowered_query
        for marker in (" where ", " with ", " entries with ", " records with ", "show ", "list ", "display ")
    )


def _split_question_marks(query: str) -> list[str]:
    parts = re.split(r"(?<=[?？])\s*", query)
    return [part.strip() for part in parts if part.strip()]


def _split_numbered_list(query: str) -> list[str]:
    items = re.split(r"(?:\n\s*|\s+)(?:\d+[\.\)、]|[(（]\d+[)）])\s*", query)
    items = [item.strip() for item in items if item.strip()]
    if len(items) > 1 and not re.match(r"^\d+", items[0]):
        items = items[1:]
    return items or [query]


def _split_conjunctions(query: str) -> list[str]:
    parts = re.split(
        r"\s+(?:and also|and then|and|also|additionally|furthermore|moreover|then|next)\s+|"
        r"(?:并且|以及|另外|同时|然后|再|顺便|而且|还有|并|和)",
        query,
        flags=re.IGNORECASE,
    )
    return [part.strip() for part in parts if part.strip()]


def _has_multiple_result_shapes(query: str) -> bool:
    return _result_shape_count(query) >= 2


def _detect_dependencies(sub_questions: list[SubQuestion]) -> None:
    for i, sq in enumerate(sub_questions):
        text_lower = sq.text.lower()

        if i > 0:
            ref_markers = ("these", "those", "the above", "above", "这些", "那些", "上述", "其中", "基于", "based on")
            if any(marker in text_lower for marker in ref_markers):
                sq.dependency = DependencyType.RESULT_DEPENDENT
                sq.depends_on_indices = [i - 1]
                continue

            compare_markers = ("compare", "comparison", "versus", "vs", "比较", "对比", "差异")
            if any(marker in text_lower for marker in compare_markers):
                sq.dependency = DependencyType.COMPARISON_DEPENDENT
                sq.depends_on_indices = [i - 1]
                continue

            if any(marker in text_lower for marker in ("summarize", "summary", "analyze", "analysis", "总结", "分析", "推测")):
                sq.dependency = DependencyType.POSTPROCESS_DEPENDENT
                sq.depends_on_indices = [i - 1]
                continue

            sq.dependency = DependencyType.SHARED_SCOPE


class MultiTaskDecomposer:
    """Detect when a query contains multiple tasks and decompose it."""

    def __init__(self, llm_call=None):
        self._llm_call = llm_call

    def is_multi_task(self, query: str) -> bool:
        """Quick gate: determine if the query likely contains multiple tasks."""
        if not query or not query.strip():
            return False
        if _is_single_task(query):
            return False

        if _count_question_marks(query) >= 2:
            return True
        if _has_numbered_list(query):
            return True
        if _has_connector(query) and _has_multiple_result_shapes(query):
            return True
        return False

    def decompose(self, query: str) -> list[SubQuestion]:
        """Split a multi-task query into sub-questions with dependency info."""
        if not self.is_multi_task(query):
            return [SubQuestion(index=0, text=query, dependency=DependencyType.INDEPENDENT, original_order=0)]

        candidates: list[str]
        if _has_numbered_list(query):
            candidates = _split_numbered_list(query)
        elif _count_question_marks(query) >= 2:
            candidates = _split_question_marks(query)
        elif _has_connector(query) and _has_multiple_result_shapes(query):
            candidates = _split_conjunctions(query)
        else:
            candidates = [query]

        if not candidates or len(candidates) <= 1:
            if self._llm_call:
                candidates = self._llm_decompose(query)
            if not candidates or len(candidates) <= 1:
                return [SubQuestion(index=0, text=query, dependency=DependencyType.INDEPENDENT, original_order=0)]

        sub_questions: list[SubQuestion] = []
        for i, text in enumerate(candidates):
            text = text.strip()
            if not text:
                continue
            if any(kw in text.lower() for kw in ("how many", "what", "which", "list", "show", "count", "多少", "哪些", "是什么")):
                if not text.rstrip().endswith(("?", "？")):
                    text = text.rstrip() + "?"
            sub_questions.append(
                SubQuestion(
                    index=i,
                    text=text,
                    dependency=DependencyType.INDEPENDENT,
                    original_order=i,
                )
            )

        _detect_dependencies(sub_questions)
        return sub_questions

    def _llm_decompose(self, query: str) -> list[str]:
        """Use LLM to decompose a complex multi-task query."""
        try:
            from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

            if not DEEPSEEK_API_KEY:
                return []

            response = post_chat_completions(
                DEEPSEEK_API_BASE,
                DEEPSEEK_API_KEY,
                {
                    "model": DEEPSEEK_MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a query decomposer. Given a user message that may contain "
                                "multiple independent questions, split it into separate sub-questions. "
                                "Return a JSON object with a `questions` array of strings. Keep each "
                                "sub-question as close to the original as possible. Do not merge, "
                                "combine, or invent new questions. If there is only one question, "
                                "return a single-element array."
                            ),
                        },
                        {"role": "user", "content": query},
                    ],
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                },
                timeout=60,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                for key in ("questions", "sub_questions", "items", "parts"):
                    value = parsed.get(key)
                    if isinstance(value, list):
                        return [str(item).strip() for item in value if str(item).strip()]
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
            return []
        except Exception:
            return []
