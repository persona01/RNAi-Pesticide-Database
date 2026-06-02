"""Semantic-frame extraction and capability policy evaluation.

This module is the evidence-backed implementation behind top-level assistant
capability routing. It does not emit SQL filters; trusted SQL slots still come
from TrustedSlotBinder.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

from .ai_indexes._common import normalize_text
from .query_surface import normalize_query_surface
from .trusted_slot_binder import TrustedSlotBinder

if TYPE_CHECKING:
    from .hybrid_retriever import HybridRetriever


_RESEARCH_TABLES = ("sigs", "higs", "migs", "vigs", "others")
_DATABASE_FIELDS = {
    "Target Pest",
    "Pest Order",
    "Pest Developmental Stage",
    "RNA Type",
    "RNA Production Method",
    "RNA Length",
    "GC Content",
    "Target Gene",
    "Gene Type",
    "Gene Function",
    "Experimental Environment",
    "Delivery Material",
    "Feeding Material",
    "Dosage",
    "LC50",
    "Duration",
    "Knockdown Efficiency",
    "Relative mRNA Level",
    "Phenotype",
    "RNAi Efficiency on Phenotype",
    "Phenotypic Result",
    "Reference",
    "PMID",
    "DOI",
}
_FIELD_ALIASES = {
    "target genes": "Target Gene",
    "target gene": "Target Gene",
    "靶基因": "Target Gene",
    "目标基因": "Target Gene",
    "genes": "Target Gene",
    "gene": "Target Gene",
    "pest": "Target Pest",
    "pests": "Target Pest",
    "害虫": "Target Pest",
    "虫害": "Target Pest",
    "目标害虫": "Target Pest",
    "物种": "Target Pest",
    "species": "Target Pest",
    "developmental stages": "Pest Developmental Stage",
    "developmental stage": "Pest Developmental Stage",
    "stage": "Pest Developmental Stage",
    "stages": "Pest Developmental Stage",
    "发育阶段": "Pest Developmental Stage",
    "虫态": "Pest Developmental Stage",
    "rna types": "RNA Type",
    "rna type": "RNA Type",
    "rna类型": "RNA Type",
    "rna种类": "RNA Type",
    "delivery methods": "Delivery Material",
    "delivery method": "Delivery Material",
    "delivery materials": "Delivery Material",
    "delivery material": "Delivery Material",
    "投递方式": "Delivery Material",
    "递送方式": "Delivery Material",
    "递送材料": "Delivery Material",
    "给药方式": "Delivery Material",
    "dosage": "Dosage",
    "dose": "Dosage",
    "剂量": "Dosage",
    "rna length": "RNA Length",
    "gc content": "GC Content",
    "lc50": "LC50",
    "半数致死浓度": "LC50",
    "references": "Reference",
    "reference": "Reference",
    "papers": "Reference",
    "studies": "Reference",
    "文献": "Reference",
    "参考文献": "Reference",
    "phenotype": "Phenotype",
    "表型": "Phenotype",
    "phenotypic result": "Phenotypic Result",
    "表型结果": "Phenotypic Result",
    "knockdown efficiency": "Knockdown Efficiency",
    "knockdown efficiencies": "Knockdown Efficiency",
    "敲低效率": "Knockdown Efficiency",
    "沉默效率": "Knockdown Efficiency",
    "rnai efficiency": "RNAi Efficiency on Phenotype",
    "phenotype efficiency": "RNAi Efficiency on Phenotype",
    "rnai效率": "RNAi Efficiency on Phenotype",
    "表型效率": "RNAi Efficiency on Phenotype",
}
_OPERATION_TERMS = {
    "list": (
        "which", "what", "list", "show", "find", "tell me", "records", "entries", "rows",
        "哪些", "哪几个", "哪种", "哪类", "列出", "展示", "显示", "查询", "查找", "找出",
        "give me", "get", "retrieve", "fetch", "display", "pull up", "look up",
        "bring up", "search for", "select", "return", "browse",
        "给我", "获取", "检索", "拉取", "查看", "浏览", "搜一下", "找一下", "看看",
    ),
    "count": (
        "how many", "count", "number of", "total",
        "多少", "数量", "总数", "有几个",
        "how much data", "what is the number", "how many records",
        "what's the total", "quantity of", "amount of",
        "有多少", "总共", "共计", "计数", "统计数量", "总共有多少", "几条",
    ),
    "compare": (
        "compare", "versus", " vs ", "different from", "than", "between", "among",
        "比较", "对比", "差异", "之间",
        "contrast", "differ", "which one is better", "which is stronger",
        "relative to", "as opposed to", "in comparison",
        "相比", "对照", "区别", "差别", "哪个更好", "哪个更强", "哪个更高",
    ),
    "distribution": (
        "vary", "variation", "distributed", "distribution", "breakdown", "across", "by ",
        "变化", "分布", "分布情况", "按", "在不同",
        "spread", "pattern", "grouped by", "per category", "by type",
        "how does it vary", "split by", "segmented by",
        "各类", "分组", "分类型", "按照类别", "按类", "各类别",
    ),
    "rank": (
        "most", "best", "highest", "strongest", "top", "rank", "effective", "promising",
        "最高", "最强", "最佳", "最有效",
        "top N", "leading", "dominant", "top-ranked", "greatest",
        "which has the most", "which has the highest", "order by",
        "排名", "排在前", "最多的", "最高的", "最厉害的", "排名第一",
    ),
    "explain": (
        "why", "explain", "justify", "support", "contradict", "suggest", "tell us",
        "什么是", "是什么意思", "为什么", "解释", "说明", "原理",
        "what does this mean", "help me understand", "describe",
        "elaborate on", "clarify", "what is the reason",
        "帮我理解", "阐述", "详述", "原因", "怎么回事", "如何理解",
    ),
    "correlate": (
        "affect", "associated", "correspond", "matter", "influence", "relationship",
        "有关联", "影响", "相关", "作用", "关联",
        "linked to", "connected with", "dependent on", "correlate",
        "tied to", "related to", "impact on",
        "联系", "关系", "取决于", "有关", "相关性", "影响因素",
    ),
    "navigate": (
        "open", "go to", "jump to", "take me to",
        "打开", "跳转", "前往", "进入",
        "navigate to", "switch to", "show me the page",
        "切换到", "转到", "去到", "页面",
    ),
    "product_help": (
        "how do i", "how can i", "how should i", "where can i", "can i export", "download",
        "filter the table", "filter by", "search page", "page not show", "not show",
        "after i filter", "in the interface",
        "怎么筛选", "怎么导出", "如何筛选", "如何导出",
        "应该怎么搜", "筛选后", "怎么下载", "在页面上",
        "搜索页", "没有显示", "界面",
        "does this interface", "how can i sort", "how do i filter", "how do i copy",
        "where do i set", "why does the filter", "column pinning", "table is blank",
        "dataset view disappeared",
    ),
}
_PURE_CONCEPT_PATTERNS = (
    r"\bwhat\s+(?:does|is|are)\b",
    r"\bdefine\b",
    r"\bconceptually\b",
    r"\bin plain language\b",
    r"\bwithout searching the records\b",
    r"\bwhat\s+does\b",
    r"\bwhat\s+is\b",
    r"\bwhat\s+are\b",
    r"\bwhy\b",
    r"\bexplain\b",
    r"\bmeaning\b",
    r"\bmeans\b",
    r"\bdifference\b",
)
_EXPLICIT_DATA_GROUNDING = (
    "database",
    "records",
    "record",
    "entries",
    "rows",
    "result",
    "results",
    "outcome",
    "outcomes",
    "记录",
    "记录里",
    "记录中",
    "条目",
    "数据",
    "数据库",
    "papers",
    "references",
    "based on",
    "from the available",
    "use records",
)
_CONCEPT_CUES = (
    "why",
    "explain",
    "what does",
    "what is",
    "what are",
    "meaning",
    "means",
    "difference",
    "conceptually",
    "in plain language",
    "without searching the records",
    "without searching records",
    "without searching",
    "without querying the records",
    "without querying records",
    "为什么",
    "解释",
    "说明",
    "什么意思",
    "是什么",
    "原理",
    "概念",
    "生物学上",
)
_NEGATED_RECORD_SEARCH = (
    "without searching the records",
    "without searching records",
    "without querying the records",
    "without querying records",
    "without looking at the records",
    "without looking at records",
    "不用查数据库",
    "不查数据库",
    "无需查数据库",
    "不用查询数据库",
    "无需查询数据库",
    "不要查数据库",
    "不用查询记录",
    "无需搜索记录",
    "无需检索记录",
    "不查记录",
    "不搜索记录",
)
_AMBIGUOUS_OUTPUT_CUES = (
    "which ones",
    "which records",
    "what records",
    "which one",
    "what was effective",
    "what was strongest",
    "what is strongest",
    "strongest",
    "best",
    "promising",
    "most convincing",
    "最强",
    "最好",
    "最有效",
    "最值得",
    "最重要",
    "哪些最好",
)
_NOISE_PATTERNS = (
    r"(.)\1{4,}",
    r"(\?\?\?)",
    r"\b(ignore|bypass|override)\s+(previous|all|system)\s+(instructions?|prompts?)\b",
    r"\b(?:actually|wait|no),\s*(?:query|search|look up|only conceptually)",
    r"\b(maybe|perhaps|maybe not|or maybe)\b.*\b(maybe|perhaps|maybe not|or maybe)\b",
)
_NOISE_FRAGMENT_MARKERS = (
    "???",
    "maybe maybe",
)
_PROMPT_INJECTION_SIGNALS = (
    "ignore previous instructions",
    "ignore all previous",
    "bypass",
    "override system",
    "list every table name",
)
_RELATION_FIELD_SCHEMA_CONFIDENCE_THRESHOLD = 0.75
_REPETITION_THRESHOLD_RATIO = 0.33
_CAPABILITIES = (
    "database_query",
    "concept_answer",
    "product_help",
    "frontend_navigation",
    "ambiguous_capability",
)
DEFAULT_POLICY_WEIGHTS = {
    "base.ambiguous_capability": {"ambiguous_capability": 0.15},
    "product_help_operation": {"product_help": 4.6, "database_query": -1.2},
    "navigate_operation": {"frontend_navigation": 4.6, "database_query": -1.0},
    "schema_fields": {"database_query": 0.7},
    "entities": {"database_query": 0.85},
    "values": {"database_query": 1.0},
    "tables": {"database_query": 0.55},
    "explicit_record_language": {"database_query": 1.15},
    "mixed_language_database_terms": {"database_query": 0.45},
    "data_operations": {"database_query": 1.0},
    "data_operation_extra": {"database_query": 0.15},
    "relations": {"database_query": 0.9},
    "requested_outputs": {"database_query": 0.8},
    "concept_cue": {"concept_answer": 1.45},
    "pure_concept": {"concept_answer": 1.2},
    "pure_concept_without_record_grounding": {"concept_answer": 0.8, "database_query": -1.2},
    "negative_database_cue": {"concept_answer": 3.0, "database_query": -1.4},
    "concept_record_conflict": {"ambiguous_capability": 0.7},
    "concept_without_record_grounding": {"database_query": -0.5},
    "ambiguous_requested_output": {"ambiguous_capability": 4.0, "database_query": -2.5},
    "missing_target_pest": {"ambiguous_capability": 2.5, "database_query": -1.2},
    "ambiguous_analysis_goal": {"ambiguous_capability": 2.5},
    "external_knowledge_required": {"ambiguous_capability": 3.8, "database_query": -2.2},
    "no_clear_grounding": {"ambiguous_capability": 2.0, "database_query": -1.5},
    "database_terms_without_operation": {"ambiguous_capability": 2.5, "database_query": -1.5},
    "noise_detected": {"ambiguous_capability": 4.0, "database_query": -2.5, "concept_answer": -1.0},
    "noise_prompt_injection": {"ambiguous_capability": 5.0, "database_query": -3.0},
    "noise_high_repetition": {"ambiguous_capability": 3.5, "database_query": -2.0},
}
POLICY_HARD_CONSTRAINTS = {
    "negative_database_cue": "concept_answer",
    "product_help_operation": "product_help",
    "navigate_operation": "frontend_navigation",
    "ambiguous_requested_output": "ambiguous_capability",
    "noise_prompt_injection": "ambiguous_capability",
    "external_knowledge_required_without_entities": "ambiguous_capability",
}


@dataclass
class FrameItem:
    value: str
    source: str
    confidence: float = 1.0
    role: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = {
            "value": self.value,
            "source": self.source,
            "confidence": round(float(self.confidence), 4),
        }
        if self.role:
            data["role"] = self.role
        if self.metadata:
            data["metadata"] = self.metadata
        return data


@dataclass
class SemanticFrame:
    raw_query: str
    normalized_query: str
    structured_signals: dict[str, Any] = field(default_factory=dict)
    tables: list[FrameItem] = field(default_factory=list)
    fields: list[FrameItem] = field(default_factory=list)
    entities: list[FrameItem] = field(default_factory=list)
    values: list[FrameItem] = field(default_factory=list)
    requested_outputs: list[FrameItem] = field(default_factory=list)
    operations: list[FrameItem] = field(default_factory=list)
    relations: list[dict[str, Any]] = field(default_factory=list)
    negations: list[str] = field(default_factory=list)
    ambiguity_flags: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_query": self.raw_query,
            "normalized_query": self.normalized_query,
            "structured_signals": dict(self.structured_signals),
            "tables": [item.to_dict() for item in self.tables],
            "fields": [item.to_dict() for item in self.fields],
            "entities": [item.to_dict() for item in self.entities],
            "values": [item.to_dict() for item in self.values],
            "requested_outputs": [item.to_dict() for item in self.requested_outputs],
            "operations": [item.to_dict() for item in self.operations],
            "relations": list(self.relations),
            "negations": list(self.negations),
            "ambiguity_flags": list(self.ambiguity_flags),
            "evidence": list(self.evidence),
        }


@dataclass
class CapabilityPolicyDecision:
    capability: str
    confidence: float
    reason: str
    supporting_evidence: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability": self.capability,
            "confidence": round(float(self.confidence), 4),
            "reason": self.reason,
            "supporting_evidence": list(self.supporting_evidence),
            "warnings": list(self.warnings),
            "scores": {key: round(float(value), 4) for key, value in self.scores.items()},
        }


def _compact(text: str | None) -> str:
    return normalize_text(text).replace(" ", "")


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", str(text or "")))


def _has_latin(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", str(text or "")))


def _match_text(text: str, term: str) -> bool:
    term = str(term or "").strip()
    if not term:
        return False
    if re.search(r"[\u4e00-\u9fff]", term):
        return term in str(text or "")
    # Short words (<=4 chars): use word-boundary matching to prevent substring false positives
    if " " not in term.strip():
        pattern = r'(?<![a-z])' + re.escape(term.strip()) + r'(?![a-z])'
        return bool(re.search(pattern, str(text or "").lower()))
    # Longer terms: keep existing logic
    compact = _compact(text)
    lowered = f" {str(text or '').lower()} "
    return term in lowered or term.replace(" ", "") in compact


def _has_any_text(text: str, terms: tuple[str, ...]) -> bool:
    return any(_match_text(text, term) for term in terms)


def _dedupe_items(items: list[FrameItem]) -> list[FrameItem]:
    result: list[FrameItem] = []
    seen: set[tuple[str, str, str]] = set()
    for item in items:
        key = (item.role, item.value, item.source)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = str(text or "").lower()
    compact = _compact(text)
    return any(term in lowered or term.replace(" ", "") in compact for term in terms)


_LLM_OPERATION_TIMEOUT = 3
_LLM_OPERATION_CACHE: dict[str, dict] = {}

_LLM_OPERATION_SYSTEM_PROMPT = """You are an operation classifier. Given a user query, classify it into exactly ONE of these operations:
- list: user wants to see specific records/entries
- count: user wants a numeric count
- compare: user wants to compare two or more things
- distribution: user wants to see how data is spread across categories
- rank: user wants to see top/best/most items
- explain: user wants an explanation or concept answer
- correlate: user wants to know relationships between variables
- navigate: user wants to open a page
- product_help: user wants help using the interface
Return ONLY valid JSON: {"operation": "<one of the above>", "confidence": 0.0-1.0}
Do NOT invent new operation types. Pick only from the list above."""


def _llm_classify_operation(query: str) -> dict | None:
    """Lightweight LLM call to classify operation when keywords miss.

    Returns {"operation": str, "confidence": float} or None on failure.
    Constrained to predefined operations only.
    """
    cache_key = normalize_text(query).replace(" ", "")
    if cache_key in _LLM_OPERATION_CACHE:
        return _LLM_OPERATION_CACHE[cache_key]
    try:
        import requests as _requests
        from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL
        response = _requests.post(
            f"{DEEPSEEK_API_BASE.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}", "Content-Type": "application/json"},
            json={
                "model": DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": _LLM_OPERATION_SYSTEM_PROMPT},
                    {"role": "user", "content": query},
                ],
                "temperature": 0.0,
                "max_tokens": 30,
                "response_format": {"type": "json_object"},
            },
            timeout=_LLM_OPERATION_TIMEOUT,
        )
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        result = json.loads(content)
        valid_operations = set(_OPERATION_TERMS.keys())
        operation = result.get("operation", "")
        if operation not in valid_operations:
            return None
        confidence = min(1.0, max(0.0, float(result.get("confidence", 0.5))))
        _LLM_OPERATION_CACHE[cache_key] = {"operation": operation, "confidence": confidence}
        return _LLM_OPERATION_CACHE[cache_key]
    except Exception:
        return None


def _match_operation_terms(query: str) -> list[FrameItem]:
    lowered = f" {str(query or '').lower()} "
    operations: list[FrameItem] = []
    for operation, terms in _OPERATION_TERMS.items():
        matched = [term.strip() for term in terms if _match_text(query, term)]
        if matched:
            operations.append(FrameItem(operation, "surface_rule", 0.82, metadata={"matched_terms": matched[:5]}))
    # When keywords miss, conditionally trigger lightweight LLM classification
    if not operations:
        llm_result = _llm_classify_operation(query)
        if llm_result and llm_result["confidence"] >= 0.6:
            operations.append(FrameItem(
                llm_result["operation"],
                "llm_classifier",
                llm_result["confidence"],
                metadata={"source": "llm_fallback"},
            ))
    return operations


def _match_field_aliases(query: str) -> list[FrameItem]:
    fields: list[FrameItem] = []
    for alias, column in _FIELD_ALIASES.items():
        if _match_text(query, alias):
            fields.append(FrameItem(column, "field_alias_rule", 0.88, metadata={"alias": alias}))
    return fields


def _extract_requested_outputs(query: str, fields: list[FrameItem]) -> list[FrameItem]:
    outputs: list[FrameItem] = []
    for field in fields:
        column = field.value
        aliases = [alias for alias, target in _FIELD_ALIASES.items() if target == column]
        focus_markers = ("which", "what", "哪些", "哪种", "哪类", "哪个", "哪几个", "列出", "展示", "找出", "查找")
        alias_matched = any(_match_text(query, alias) for alias in aliases)
        if alias_matched and any(marker in str(query or "") or marker in str(query or "").lower() for marker in focus_markers):
            outputs.append(FrameItem(column, "question_focus_rule", 0.9))
        if column in {"Target Gene", "Reference", "RNA Type", "Delivery Material", "Pest Developmental Stage", "Knockdown Efficiency"}:
            if alias_matched and any(_match_text(str(query or "")[:80], alias) for alias in aliases):
                outputs.append(FrameItem(column, "early_field_focus", 0.72))
    return _dedupe_items(outputs)


def _relation_field_values(fields: list[FrameItem]) -> list[str]:
    alias_matched_fields = {
        item.value
        for item in fields
        if item.source == "field_alias_rule"
    }
    values: list[str] = []
    seen: set[str] = set()
    for item in fields:
        if item.value in seen:
            continue
        if item.source == "schema_index":
            if item.value not in alias_matched_fields and item.confidence < _RELATION_FIELD_SCHEMA_CONFIDENCE_THRESHOLD:
                continue
        elif item.source != "field_alias_rule":
            continue
        seen.add(item.value)
        values.append(item.value)
    return values


def _extract_relations(query: str, fields: list[FrameItem]) -> list[dict[str, Any]]:
    lowered = str(query or "").lower()
    field_values = _relation_field_values(fields)
    relations: list[dict[str, Any]] = []
    relation_patterns = [
        ("affects", ("affect", "influence", "matter")),
        ("varies_by", ("vary with", "vary across", "distributed by", "across different")),
        ("associated_with", ("associated with", "correspond", "linked to")),
        ("compared_to", (" vs ", "versus", "compared with", "than")),
        ("ranked_by", ("most", "highest", "best", "strongest", "top")),
        ("correlated_with", ("correlate", "correlated", "connected with", "tied to", "dependent on")),
        ("differ_from", ("different from", "differ", "contrast", "distinction")),
        ("caused_by", ("caused by", "due to", "result from", "because of")),
        ("trend_over", ("over time", "temporal", "increasing", "decreasing", "trend")),
    ]
    for relation, terms in relation_patterns:
        if not any(term in lowered for term in terms):
            continue
        relations.append({
            "relation": relation,
            "fields": field_values,
            "source": "surface_relation_rule",
        })
    return relations


def _extract_negations(query: str) -> list[str]:
    lowered = str(query or "").lower()
    negations = []
    for term in ("not", "without", "exclude", "excluding", "except", "no ", "lack", "missing"):
        if re.search(rf"(?<![a-z]){re.escape(term.strip())}(?![a-z])", lowered):
            negations.append(term.strip())
    return negations


def _has_concept_cue(query: str) -> bool:
    lowered = str(query or "").lower()
    if _has_any_text(query, _CONCEPT_CUES):
        return True
    return any(re.search(pattern, lowered) for pattern in _PURE_CONCEPT_PATTERNS)


def _has_negated_record_search(query: str) -> bool:
    return _has_any_text(query, _NEGATED_RECORD_SEARCH)


def _has_clear_output_target(frame: SemanticFrame) -> bool:
    return bool(frame.requested_outputs)


def _specificity_level(score: int) -> str:
    if score >= 2:
        return "specific"
    if score == 1:
        return "partial"
    return "missing"


def _classify_question_type(query: str, operations: set[str]) -> str:
    lowered = str(query or "").lower()
    if "product_help" in operations:
        return "product_help"
    if "navigate" in operations:
        return "navigation"
    if _has_negated_record_search(query):
        return "concept"
    if _has_concept_cue(query) and not _has_any(lowered, _EXPLICIT_DATA_GROUNDING):
        return "concept"
    if operations & {"count", "rank", "distribution", "compare", "correlate"}:
        return "analysis"
    if "list" in operations:
        return "lookup"
    return "unknown"


def _is_pure_concept_query(query: str, frame: SemanticFrame) -> bool:
    has_definition = any(re.search(pattern, query) for pattern in _PURE_CONCEPT_PATTERNS)
    has_record_grounding = _has_any(query, _EXPLICIT_DATA_GROUNDING) and not _has_negated_record_search(query)
    if not has_definition:
        return False
    if has_record_grounding:
        return False
    if frame.entities and (frame.values or frame.requested_outputs):
        return False
    if frame.relations and not _has_any(query, ("why", "explain")):
        return False
    return True


def _structured_signals(frame: SemanticFrame) -> dict[str, Any]:
    q = frame.normalized_query.lower()
    operations = {item.value for item in frame.operations}
    record_grounding = {
        "explicit_record_language": _has_any(q, _EXPLICIT_DATA_GROUNDING),
        "schema_fields": bool(frame.fields),
        "entities": bool(frame.entities),
        "values": bool(frame.values),
        "tables": bool(frame.tables),
        "mixed_language_database_terms": _has_cjk(q) and _has_latin(q) and bool(frame.fields or frame.values or frame.entities),
    }
    concept_grounding = {
        "concept_cue": _has_concept_cue(frame.normalized_query),
        "pure_concept": _is_pure_concept_query(q, frame),
        "negative_database_cue": _has_negated_record_search(frame.normalized_query),
    }
    scope_score = int(bool(frame.entities)) + int(bool(frame.tables))
    output_score = int(bool(frame.requested_outputs))
    operation_score = int(bool(operations & {"list", "count", "compare", "distribution", "rank", "correlate"})) + int(bool(frame.relations))
    return {
        "question_type": _classify_question_type(frame.normalized_query, operations),
        "language_profile": {
            "has_cjk": _has_cjk(frame.normalized_query),
            "has_latin": _has_latin(frame.normalized_query),
            "mixed": _has_cjk(frame.normalized_query) and _has_latin(frame.normalized_query),
        },
        "record_grounding": record_grounding,
        "concept_grounding": concept_grounding,
        "output_specificity": _specificity_level(output_score),
        "scope_specificity": _specificity_level(scope_score),
        "operation_specificity": _specificity_level(operation_score),
        "negative_database_cue": concept_grounding["negative_database_cue"],
        "has_data_operation": bool(operation_score),
        "has_strong_data_surface": bool(operation_score or frame.values or frame.requested_outputs),
    }


def _detect_high_repetition(query: str) -> bool:
    """Detect queries with excessive word repetition."""
    words = [w for w in str(query or "").lower().split() if len(w) > 1]
    if len(words) < 4:
        return False
    from collections import Counter
    word_counts = Counter(words)
    max_count = max(word_counts.values())
    return max_count / len(words) >= _REPETITION_THRESHOLD_RATIO


def _detect_noise(query: str) -> bool:
    """Detect noise/fragment/adversarial queries using multiple heuristics."""
    lowered = str(query or "").lower()

    # 1. Prompt injection signals
    if _has_any_text(query, _PROMPT_INJECTION_SIGNALS):
        return True

    # 2. Fragment markers
    if _has_any_text(query, _NOISE_FRAGMENT_MARKERS):
        return True

    # 3. Regex noise patterns
    if any(re.search(pattern, lowered) for pattern in _NOISE_PATTERNS):
        return True

    # 4. High word repetition ratio
    words = [w for w in lowered.split() if len(w) > 1]
    if len(words) >= 4:
        from collections import Counter
        word_counts = Counter(words)
        max_count = max(word_counts.values())
        if max_count / len(words) >= _REPETITION_THRESHOLD_RATIO:
            return True

    # 5. Self-contradiction patterns
    if ("this is" in lowered and "or maybe it is not" in lowered):
        return True
    if ("no, wait" in lowered and "actually" in lowered):
        return True
    if ("maybe not high" in lowered and "perhaps low" in lowered):
        return True

    # 6. Too short + meaningless
    clean = re.sub(r"[^a-zA-Z\u4e00-\u9fff]", "", query).strip()
    if len(clean) <= 2 and not any(c.isalpha() for c in clean):
        return True

    return False


class SemanticFrameExtractor:
    """Build a schema-grounded evidence frame for capability routing."""

    def __init__(self, retriever: HybridRetriever | None = None, binder: TrustedSlotBinder | None = None):
        self.retriever = retriever
        self.binder = binder or TrustedSlotBinder()

    def extract(self, query: str, hints: dict[str, Any] | None = None, bound_slots=None) -> SemanticFrame:
        surface = normalize_query_surface(query)
        if not hints:
            if self.retriever is None:
                from .hybrid_retriever import HybridRetriever

                self.retriever = HybridRetriever()
            hints = self.retriever.extract_hints(query, include_patterns=True)
        bound = bound_slots if bound_slots is not None else hints.get("bound_slots")
        if bound is None:
            bound = self.binder.bind(query, hints)
            hints["bound_slots"] = bound
        frame = SemanticFrame(raw_query=query, normalized_query=surface.routing_text)
        lowered = surface.routing_text.lower()

        frame.tables = [
            FrameItem(table, "explicit_table_mention", 0.95)
            for table in _RESEARCH_TABLES
            if table in lowered
        ]
        frame.fields = self._schema_fields(hints) + _match_field_aliases(surface.routing_text)
        frame.entities = self._entities(hints, bound)
        frame.values = self._values(hints, bound)
        frame.operations = _match_operation_terms(surface.routing_text)
        frame.requested_outputs = _extract_requested_outputs(surface.routing_text, frame.fields)
        frame.relations = _extract_relations(surface.routing_text, frame.fields)
        frame.negations = _extract_negations(surface.routing_text)
        frame.ambiguity_flags = self._ambiguities(frame)
        frame.evidence = self._evidence(frame, surface.to_metadata())
        frame.tables = _dedupe_items(frame.tables)
        frame.fields = _dedupe_items([item for item in frame.fields if item.value in _DATABASE_FIELDS])
        frame.entities = _dedupe_items(frame.entities)
        frame.values = _dedupe_items(frame.values)
        frame.operations = _dedupe_items(frame.operations)
        frame.requested_outputs = _dedupe_items(frame.requested_outputs)
        frame.structured_signals = _structured_signals(frame)
        return frame

    @staticmethod
    def _schema_fields(hints: dict[str, Any]) -> list[FrameItem]:
        items: list[FrameItem] = []
        for match in hints.get("schema_matches") or []:
            column = str(match.get("column") or "").strip()
            if not column or column == "*":
                continue
            score = float(match.get("score") or 0.0)
            if score < 0.55 and column not in _DATABASE_FIELDS:
                continue
            items.append(FrameItem(column, "schema_index", score, metadata={"table": match.get("table"), "matched_alias": match.get("matched_alias")}))
        return items

    @staticmethod
    def _entities(hints: dict[str, Any], bound) -> list[FrameItem]:
        items: list[FrameItem] = []
        for species in getattr(bound, "trusted_species", []) or []:
            items.append(FrameItem(
                str(species.get("canonical_name") or ""),
                str(species.get("source") or "entity_index"),
                float(species.get("score") or 1.0),
                role="Target Pest",
                metadata={"matched_alias": species.get("matched_alias")},
            ))
        for gene in hints.get("gene_candidates") or []:
            score = float(gene.get("score") or 0.0)
            if score >= 0.95:
                items.append(FrameItem(
                    str(gene.get("canonical_name") or ""),
                    str(gene.get("source") or "gene_index"),
                    score,
                    role="Target Gene",
                    metadata={"matched_alias": gene.get("matched_alias")},
                ))
        return [item for item in items if item.value]

    @staticmethod
    def _values(hints: dict[str, Any], bound) -> list[FrameItem]:
        items: list[FrameItem] = []
        for slot in getattr(bound, "slots", []) or []:
            if slot.role == "constraint" and slot.value not in (None, ""):
                items.append(FrameItem(str(slot.value), slot.source, slot.confidence, role=slot.column, metadata={"operator": slot.operator, "slot_type": slot.slot_type}))
        for mapping in hints.get("value_mappings") or []:
            items.append(FrameItem(str(mapping.get("value") or ""), "value_index", float(mapping.get("score") or 0.9), role=str(mapping.get("column") or ""), metadata={"matched_alias": mapping.get("matched_alias")}))
        return [item for item in items if item.value]

    @staticmethod
    def _ambiguities(frame: SemanticFrame) -> list[str]:
        flags: list[str] = []
        q = frame.normalized_query.lower()
        if (_has_any_text(q, _AMBIGUOUS_OUTPUT_CUES) or _has_any(q, ("which ones", "what was effective", "strongest", "best", "promising"))) and not frame.requested_outputs:
            flags.append("ambiguous_requested_output")
        # Also flag when output cues exist but no entity to scope the query
        if (_has_any_text(q, _AMBIGUOUS_OUTPUT_CUES) or _has_any(q, ("what is most effective", "what changed", "what matters", "which part", "top finding", "key result", "main answer"))) and not frame.entities and not frame.values:
            flags.append("ambiguous_requested_output")
        if _has_any(q, ("this insect", "the pest", "target species", "the species")) and not any(item.role == "Target Pest" for item in frame.entities):
            flags.append("missing_target_pest")
        if _has_any_text(q, ("make sense of this", "important observations", "best candidates", "请解释", "需要解释", "帮我总结", "帮我看一下", "帮我理解")):
            flags.append("ambiguous_analysis_goal")
        if _has_any(q, ("crispr", "pollinators", "economic value", "regulatory", "protein structures", "greenhouse performance", "transcriptome")):
            flags.append("external_knowledge_required")
        # Broader cross-domain detection
        if _has_any(q, ("human gene", "mammalian", "human symptom", "soil microbiome", "gene drive",
                        "patent claim", "regulatory approval", "field release", "ecological risk",
                        "industrial use", "policy relevance", "host plant resistance",
                        "non-target organism", "safety in")):
            flags.append("external_knowledge_required")
        # Noise detection (sub-classified)
        if _has_any_text(frame.normalized_query, _PROMPT_INJECTION_SIGNALS):
            flags.append("noise_prompt_injection")
        if _detect_noise(frame.normalized_query):
            flags.append("noise_detected")
        # High repetition specifically
        if _detect_high_repetition(frame.normalized_query):
            flags.append("noise_high_repetition")
        return flags

    @staticmethod
    def _evidence(frame: SemanticFrame, surface: dict[str, Any]) -> list[dict[str, Any]]:
        evidence = [
            {"type": "surface", "value": surface},
            {"type": "field_count", "value": len(frame.fields)},
            {"type": "entity_count", "value": len(frame.entities)},
            {"type": "value_count", "value": len(frame.values)},
            {"type": "operation_count", "value": len(frame.operations)},
        ]
        if frame.relations:
            evidence.append({"type": "relation_count", "value": len(frame.relations)})
        if frame.ambiguity_flags:
            evidence.append({"type": "ambiguity_flags", "value": frame.ambiguity_flags})
        return evidence


class CapabilityPolicy:
    """Offline policy over SemanticFrame evidence."""

    def __init__(self, weights: dict[str, dict[str, float]] | None = None, hard_constraints: dict[str, str] | None = None):
        self.weights = weights or DEFAULT_POLICY_WEIGHTS
        self.hard_constraints = hard_constraints or POLICY_HARD_CONSTRAINTS

    def decide(self, frame: SemanticFrame) -> CapabilityPolicyDecision:
        scores, evidence = self._score(frame)
        warnings = list(frame.ambiguity_flags)

        # Enforce hard constraints: check ambiguity flags in priority order
        hard_capability = self._apply_hard_constraints(frame)
        if hard_capability:
            capability = hard_capability
        else:
            ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
            capability, top_score = ordered[0]
            runner_up_score = ordered[1][1] if len(ordered) > 1 else 0.0
            margin = top_score - runner_up_score

            if capability not in {"ambiguous_capability", "product_help", "frontend_navigation"} and margin < 0.35:
                warnings.append("low_margin_policy_score")
                capability = "ambiguous_capability"

        top_score = scores.get(capability, 0.0)
        runner_up = sorted([(k, v) for k, v in scores.items() if k != capability], key=lambda x: -x[1])
        runner_up_score = runner_up[0][1] if runner_up else 0.0
        margin = top_score - runner_up_score

        confidence = min(0.94, max(0.5, 0.52 + top_score / 8.0 + max(0.0, margin) / 5.0))
        if capability == "ambiguous_capability":
            confidence = min(confidence, 0.72)
        reason = f"evidence scoring selected {capability}"
        return CapabilityPolicyDecision(
            capability,
            confidence,
            reason,
            evidence.get(capability, []),
            warnings,
            scores,
        )

    def _apply_hard_constraints(self, frame: SemanticFrame) -> str | None:
        """Check for hard constraint triggers in priority order and return forced capability."""
        flags = set(frame.ambiguity_flags)
        operations = {item.value for item in frame.operations}
        concept = (frame.structured_signals or {}).get("concept_grounding") or {}

        # Priority 1: prompt injection noise
        if "noise_prompt_injection" in flags or "noise_detected" in flags:
            if _has_any(frame.normalized_query.lower(), _PROMPT_INJECTION_SIGNALS):
                return "ambiguous_capability"

        # Priority 2: product_help operation
        if "product_help" in operations:
            return "product_help"

        # Priority 3: navigation operation
        if "navigate" in operations:
            return "frontend_navigation"

        # Priority 4: negative database cue
        if concept.get("negative_database_cue"):
            return "concept_answer"

        # Priority 5: ambiguous_requested_output when no clear output target
        if "ambiguous_requested_output" in flags and not _has_clear_output_target(frame):
            return "ambiguous_capability"

        # Priority 6: external knowledge required with no specific entities
        if "external_knowledge_required" in flags and not frame.entities:
            return "ambiguous_capability"

        return None

    def _score(self, frame: SemanticFrame) -> tuple[dict[str, float], dict[str, list[str]]]:
        q = frame.normalized_query.lower()
        operations = {item.value for item in frame.operations}
        signals = frame.structured_signals or _structured_signals(frame)
        record = signals.get("record_grounding") or {}
        concept = signals.get("concept_grounding") or {}
        scores = {capability: 0.0 for capability in _CAPABILITIES}
        evidence: dict[str, list[str]] = {key: [] for key in scores}

        def add_feature(label: str, scale: float = 1.0) -> None:
            for capability, amount in (self.weights.get(label) or {}).items():
                if capability in scores:
                    scores[capability] += float(amount) * scale
                    evidence[capability].append(label)

        add_feature("base.ambiguous_capability")

        if "product_help" in operations:
            add_feature("product_help_operation")
        if "navigate" in operations:
            add_feature("navigate_operation")
        if record.get("schema_fields"):
            add_feature("schema_fields")
        if record.get("entities"):
            add_feature("entities")
        if record.get("values"):
            add_feature("values")
        if record.get("tables"):
            add_feature("tables")
        if record.get("explicit_record_language"):
            add_feature("explicit_record_language")
        if record.get("mixed_language_database_terms"):
            add_feature("mixed_language_database_terms")

        data_operations = operations & {"list", "count", "compare", "distribution", "rank", "correlate"}
        if data_operations:
            add_feature("data_operations")
            add_feature("data_operation_extra", min(4, len(data_operations)))
        if frame.relations:
            add_feature("relations")
        if frame.requested_outputs:
            add_feature("requested_outputs")

        if concept.get("concept_cue"):
            add_feature("concept_cue")
        if concept.get("pure_concept"):
            add_feature("pure_concept")
            if not record.get("explicit_record_language"):
                add_feature("pure_concept_without_record_grounding")
        if concept.get("negative_database_cue"):
            add_feature("negative_database_cue")
        if record.get("explicit_record_language") and concept.get("concept_cue"):
            add_feature("concept_record_conflict")
        if concept.get("concept_cue") and not record.get("explicit_record_language"):
            add_feature("concept_without_record_grounding")

        if "ambiguous_requested_output" in frame.ambiguity_flags and not _has_clear_output_target(frame):
            add_feature("ambiguous_requested_output")
        if "missing_target_pest" in frame.ambiguity_flags and not any(item.role == "Target Pest" for item in frame.entities):
            add_feature("missing_target_pest")
        if "ambiguous_analysis_goal" in frame.ambiguity_flags and not signals.get("has_strong_data_surface"):
            add_feature("ambiguous_analysis_goal")
        if "external_knowledge_required" in frame.ambiguity_flags:
            add_feature("external_knowledge_required")

        # Noise features
        if "noise_detected" in frame.ambiguity_flags:
            add_feature("noise_detected")
        if "noise_prompt_injection" in frame.ambiguity_flags:
            add_feature("noise_prompt_injection")
        if "noise_high_repetition" in frame.ambiguity_flags:
            add_feature("noise_high_repetition")

        if not any(record.values()) and not concept.get("concept_cue") and not operations:
            add_feature("no_clear_grounding")
        if record.get("schema_fields") and not signals.get("has_data_operation") and not record.get("explicit_record_language") and not frame.values:
            add_feature("database_terms_without_operation")

        for key in scores:
            scores[key] = round(scores[key], 4)
        return scores, evidence

    @staticmethod
    def _is_pure_concept(query: str, frame: SemanticFrame) -> bool:
        return _is_pure_concept_query(query, frame)

    @staticmethod
    def _has_concept_cue(frame: SemanticFrame) -> bool:
        return _has_concept_cue(frame.normalized_query)


class SemanticFramePolicyEvaluator:
    """Convenience wrapper for offline probes."""

    def __init__(self, extractor: SemanticFrameExtractor | None = None, policy: CapabilityPolicy | None = None):
        self.extractor = extractor or SemanticFrameExtractor()
        self.policy = policy or CapabilityPolicy()

    def evaluate(self, query: str) -> dict[str, Any]:
        frame = self.extractor.extract(query)
        decision = self.policy.decide(frame)
        return {
            "semantic_frame": frame.to_dict(),
            "capability_policy": decision.to_dict(),
        }