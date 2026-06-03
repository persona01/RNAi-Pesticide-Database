"""Shared lexical rules for the AI assistant pipeline.

These helpers keep the scope and shape resolvers aligned on the same
vocabulary, and they make phrase matching robust to whitespace and
punctuation differences such as ``RNA农药`` vs ``RNA 农药``.
"""

from __future__ import annotations

from .ai_indexes._common import normalize_text
from ._text_utils import compact_text


DEFAULT_RESEARCH_TABLES = ["sigs", "higs", "migs", "vigs", "others"]


METHOD_SCOPE_TERMS = {
    "sigs": (
        "SIGS",
        "spray-induced",
        "spray induced",
        "spray",
        "exogenous dsRNA",
        "dsRNA spray",
        "RNA spray",
        "外源",
        "喷施",
        "喷雾",
        "叶面喷施",
    ),
    "higs": (
        "HIGS",
        "host-induced",
        "host induced",
        "transgenic plant",
        "transgenic plants",
        "转基因植物",
        "宿主诱导",
        "宿主介导",
    ),
    "migs": (
        "MIGS",
        "microbe-mediated",
        "microbe mediated",
        "microbial",
        "microbe",
        "微生物介导",
        "微生物表达",
    ),
    "vigs": (
        "VIGS",
        "virus-induced",
        "virus induced",
        "viral vector",
        "病毒载体",
        "病毒介导",
    ),
}


CROSS_METHOD_TERMS = (
    "RNAI",
    "RNA农药",
    "RNA 农药",
    "RNA pesticide",
    "RNA biopesticide",
    "dsRNA",
    "siRNA",
    "hpRNA",
    "miRNA",
    "gene silencing",
    "silencing",
    "silenced",
    "knockdown",
    "knockdown efficiency",
    "silencing effect",
    "effect",
    "efficiency",
    "target gene",
    "靶基因",
    "靶标基因",
    "基因沉默",
    "沉默",
    "敲低",
    "抑制",
    "研究",
    "报道",
    "文献",
)


EVIDENCE_SCOPE_TERMS = (
    "reported",
    "report",
    "which studies",
    "which paper",
    "which papers",
    "papers",
    "studies",
    "研究报道",
    "哪些研究",
    "哪些论文",
    "哪篇论文",
    "文献",
    "报道",
    "记载",
    "发表",
)


EVIDENCE_METHOD_TERMS = (
    "dsRNA",
    "siRNA",
    "RNAi",
    "RNAI",
    "knockdown",
    "silencing",
)


EVIDENCE_TARGET_TERMS = (
    "target gene",
    "chs1",
    "gene",
    "靶基因",
    "靶标基因",
    "基因",
)


EVIDENCE_EFFECT_TERMS = (
    "silencing effect",
    "knockdown effect",
    "silenced",
    "silencing",
    "沉默效果",
    "敲低效果",
    "抑制效果",
    "基因沉默效果",
    "效果",
    "效应",
)


SUGGESTION_TERMS = (
    "建议",
    "方案",
    "方向",
    "推荐",
    "设计",
    "如何设计",
    "设计思路",
    "design",
    "designing",
)


def compact_text(text: str | None) -> str:
    return normalize_text(text).replace(" ", "")


def term_matches(query: str, term: str) -> bool:
    query_norm = normalize_text(query)
    term_norm = normalize_text(term)
    if not query_norm or not term_norm:
        return False
    query_compact = query_norm.replace(" ", "")
    term_compact = term_norm.replace(" ", "")
    return (
        term_norm in query_norm
        or query_norm in term_norm
        or term_compact in query_compact
        or query_compact in term_compact
    )


def contains_any(query: str, terms: tuple[str, ...] | list[str]) -> bool:
    return any(term_matches(query, term) for term in terms)


def ordered_research_tables(tables: list[str]) -> list[str]:
    selected = {str(table).strip().lower() for table in tables}
    return [table for table in DEFAULT_RESEARCH_TABLES if table in selected]

