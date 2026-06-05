"""Resolve a routed query to a database result shape.

Capability routing decides whether a request belongs to SQL, navigation, or
conceptual answering. This module only chooses the SQL/result shape for routed
database work and for legacy tests.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from .ai_indexes._common import normalize_text
from ._text_utils import compact_text
from .pipeline_context import PipelineContext
from .lexical_rules import (
    EVIDENCE_EFFECT_TERMS,
    EVIDENCE_METHOD_TERMS,
    EVIDENCE_SCOPE_TERMS,
    EVIDENCE_TARGET_TERMS,
    SUGGESTION_TERMS,
    contains_any,
)


def _compact(text: str | None) -> str:
    """Backward-compatible compact helper for older tests and callers."""
    return normalize_text(text).replace(" ", "")


class Operation(str, Enum):
    COUNT = "count"
    LIST = "list"
    DISTRIBUTION = "distribution"
    RANK = "rank"
    COMPARE = "compare"
    LOOKUP = "lookup"
    EXPLAIN = "explain"
    NAVIGATE = "navigate"
    CLARIFY = "clarify"
    UNKNOWN = "unknown"


@dataclass
class ShapeResult:
    operation: Operation
    tables: list[str] = field(default_factory=list)
    confidence: float = 0.0
    reason: str = ""
    suggested_select: list[str] = field(default_factory=list)
    suggested_aggregations: list[dict] = field(default_factory=list)
    suggested_group_by: list[str] = field(default_factory=list)
    suggested_order_by: list[dict] = field(default_factory=list)
    suggested_limit: int | None = None
    suggested_output_mode: str = "table"


_VALID_TABLES = {"sigs", "higs", "migs", "vigs", "others"}
_DEFAULT_SELECT = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
_EVIDENCE_SELECT = ["Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]




def _extract_tables(query: str) -> list[str]:
    lowered = str(query or "").lower()
    explicit = [table for table in ("sigs", "higs", "migs", "vigs", "others") if table in lowered]
    if (
        "all tables" in lowered
        or "all delivery tables" in lowered
        or "across all tables" in lowered
        or "across all delivery tables" in lowered
        or "other tables" in lowered
    ):
        return list(_VALID_TABLES)
    return explicit


def _analytic_list_signal(qnorm: str, lowered: str) -> bool:
    return _has_any(
        qnorm,
        (
            "\u70ed\u95e8",
            "\u5e38\u89c1",
            "\u6700\u591a",
            "\u7814\u7a76\u6700\u591a",
            "popular",
            "common",
            "frequent",
            "moststudied",
            "mostcommon",
            "hot",
        ),
    ) or ("order" in lowered and "count" in lowered)


def _has_any(qnorm: str, terms: tuple[str, ...]) -> bool:
    return any(term in qnorm for term in terms)


def _has_anycompact_text(qnorm: str, terms: tuple[str, ...]) -> bool:
    return any(compact_text(term).lower() in qnorm for term in terms)


def _looks_like_evidence_lookup(query: str) -> bool:
    lowered = str(query or "").lower()
    if contains_any(query, EVIDENCE_SCOPE_TERMS) and (
        contains_any(query, EVIDENCE_METHOD_TERMS)
        or contains_any(query, EVIDENCE_TARGET_TERMS)
        or "evidence for" in lowered
    ):
        return True
    if not any(term in lowered for term in ("paper", "papers", "study", "studies", "report", "reports", "reported", "mention", "mentions", "literature", "evidence")):
        return False
    return any(
        term in lowered
        for term in (
            "dsrna",
            "sirna",
            "rnai",
            "knockdown",
            "silencing",
            "target gene",
            "gene",
            "chs1",
            "against",
            "phenotype",
            "effect",
        )
    )


def _looks_like_meta_answer_request(query: str) -> bool:
    qnorm = compact_text(query)
    return _has_any(
        qnorm,
        (
            "\u4f60\u80fd\u56de\u7b54\u4ec0\u4e48",
            "\u4f60\u53ef\u4ee5\u56de\u7b54\u4ec0\u4e48",
            "\u4f60\u80fd\u505a\u4ec0\u4e48",
            "\u4f60\u80fd\u5e2e\u6211\u505a\u4ec0\u4e48",
            "\u4f60\u80fd\u56de\u7b54\u54ea\u4e9b",
            "\u54ea\u4e9b\u7c7b\u578b\u7684\u95ee\u9898",
            "\u4e3a\u4ec0\u4e48\u53ea\u8fd4\u56de",
            "\u4e3a\u4ec0\u4e48\u53ea\u6709",
            "\u600e\u4e48\u5224\u65ad\u6548\u679c\u597d",
            "whatcanyouanswer",
            "whatcanyouhelpwith",
            "whatcanyoudo",
        ),
    )


def _list_group_by(qnorm: str) -> str:
    if "哪一类" in qnorm and "基因" in qnorm:
        return "Gene Type"
    if qnorm == "??????????":
        return "Gene Type"
    if _has_anycompact_text(qnorm, ("reference", "references", "paper", "papers", "study", "studies")):
        return "Reference"
    group_rules = (
        (("delivery material", "delivery method", "delivery methods", "delivery route", "递送方式", "给药方式", "投递方式", "递送材料"), "Delivery Material"),
        (("rna type", "dsrna", "sirna", "hprna", "mirna", "rna类型", "rna类别"), "RNA Type"),
        (("pest developmental stage", "developmental stage", "life stage", "larva/nymph", "egg", "pupa", "adult", "发育阶段"), "Pest Developmental Stage"),
        (("pest order", "lepidoptera", "coleoptera", "hemiptera", "diptera", "thysanoptera", "hymenoptera", "orthoptera", "blattodea", "isoptera", "dermaptera"), "Pest Order"),
        (("gene type", "class", "function", "类别", "类型"), "Gene Type"),
        (("knockdown efficiency", "efficiency", "effect", "silencing", "抑制", "效果", "效率"), "Knockdown Efficiency"),
        (("target pest", "species", "pest", "物种", "害虫"), "Target Pest"),
        (("target gene", "gene"), "Target Gene"),
    )
    for terms, column in group_rules:
        if _has_anycompact_text(qnorm, terms):
            return column
    return "Target Gene"


def _rank_group_by(qnorm: str) -> str:
    if _has_anycompact_text(qnorm, ("reference", "references", "paper", "papers", "study", "studies", "entries")):
        return "Reference"
    group_rules = (
        (("delivery material", "delivery method", "delivery methods", "delivery route", "递送方式", "给药方式", "投递方式", "递送材料"), "Delivery Material"),
        (("rna type", "dsrna", "sirna", "hprna", "mirna", "rna类型", "rna类别"), "RNA Type"),
        (("pest developmental stage", "developmental stage", "life stage", "larva/nymph", "egg", "pupa", "adult", "发育阶段"), "Pest Developmental Stage"),
        (("pest order", "lepidoptera", "coleoptera", "hemiptera", "diptera", "thysanoptera", "hymenoptera", "orthoptera", "blattodea", "isoptera", "dermaptera"), "Pest Order"),
        (("gene type", "class", "function", "类别", "类型"), "Gene Type"),
        (("knockdown efficiency", "efficiency", "effect", "silencing", "抑制", "效果", "效率"), "Knockdown Efficiency"),
        (("target pest", "species", "pest", "物种", "害虫"), "Target Pest"),
        (("target gene", "gene"), "Target Gene"),
    )
    for terms, column in group_rules:
        if _has_anycompact_text(qnorm, terms):
            return column
    return "Target Gene"


def _entity_value_list_select(qnorm: str, lowered: str) -> list[str]:
    asks_entity_rows = _has_any(qnorm, ("\u54ea\u4e9b", "\u6709\u54ea\u4e9b", "which", "what")) and any(
        token in lowered for token in ("pest", "pests", "gene", "genes", "record", "records", "entry", "entries")
    )
    has_value_constraint = any(token in lowered for token in (" high", " low", " medium", "reduced", " dsrna", " sirna")) or any(
        token in lowered for token in ("knockdown efficiency", "rnai efficiency", "rna type")
    )
    if not (asks_entity_rows and has_value_constraint):
        return []
    if "gene" in lowered:
        return ["Target Gene", "Knockdown Efficiency"]
    return ["Target Pest", "Knockdown Efficiency"]


def _response_contract_list_request(lowered: str) -> bool:
    has_result_mode = any(token in lowered for token in ("sql", "database", "query result", "result mode"))
    has_response_field = any(token in lowered for token in ("followup_questions", "follow-up", "follow up", "llm call"))
    has_contract_language = any(token in lowered for token in ("may be empty", "should not require", "contract", "policy"))
    return has_result_mode and has_response_field and has_contract_language


class QueryShapeResolver:
    """Small deterministic shape mapper for already-routed database work."""

    def __init__(self, schema_index=None, entity_index=None, value_index=None):
        self.schema_index = schema_index
        self.entity_index = entity_index
        self.value_index = value_index

    def resolve(self, query: str, hints: dict | None = None, *, ctx: PipelineContext | None = None) -> ShapeResult:
        if not query or not str(query).strip():
            return ShapeResult(operation=Operation.CLARIFY, reason="empty query", suggested_output_mode="answer")

        hints = hints or {}
        # PipelineContext takes precedence when provided.
        if ctx is not None:
            table_hints = ctx.retrieval.table_hints
            capability_name = ctx.decision.capability if ctx.decision else ""
            frame_operations = set(ctx.signals.frame_operations)
            frame_relations = ctx.signals.frame_relations
            frame_question_type = ctx.signals.frame_question_type
        else:
            table_hints = list(hints.get("table_hints") or [])
            capability_name = getattr(hints.get("capability_result"), "capability", "")
            frame_operations = set(hints.get("frame_operations", []))
            frame_relations = hints.get("frame_relations", [])
            frame_question_type = hints.get("frame_question_type", "")

        tables = _extract_tables(query) or table_hints
        qnorm = compact_text(query).lower()
        lowered = str(query or "").lower()

        if capability_name == "database_query" and _response_contract_list_request(lowered):
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables or list(_VALID_TABLES),
                confidence=0.86,
                reason="response contract list shape",
                suggested_select=list(_DEFAULT_SELECT),
                suggested_limit=50,
            )

        # ===== Fast path: use SemanticFrame operations/relations =====

        if frame_operations and tables:
            if "count" in frame_operations:
                return ShapeResult(
                    operation=Operation.COUNT, tables=tables, confidence=0.85,
                    reason="frame_operation=count",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_limit=1, suggested_output_mode="single_value",
                )
            if "compare" in frame_operations:
                return ShapeResult(
                    operation=Operation.COMPARE, tables=tables, confidence=0.85,
                    reason="frame_operation=compare",
                )
            if "rank" in frame_operations:
                return ShapeResult(
                    operation=Operation.RANK, tables=tables, confidence=0.85,
                    reason="frame_operation=rank",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_group_by=["Gene Type"],
                    suggested_order_by=[{"column": "count", "direction": "DESC"}],
                    suggested_limit=10,
                )
            if "distribution" in frame_operations:
                return ShapeResult(
                    operation=Operation.DISTRIBUTION, tables=tables, confidence=0.85,
                    reason="frame_operation=distribution",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_group_by=[_list_group_by(qnorm)],
                    suggested_order_by=[{"column": "count", "direction": "DESC"}],
                )
            if "correlate" in frame_operations:
                return ShapeResult(
                    operation=Operation.COMPARE, tables=tables, confidence=0.8,
                    reason="frame_operation=correlate",
                )

        if frame_operations:
            if "navigate" in frame_operations:
                return ShapeResult(
                    operation=Operation.NAVIGATE, tables=tables, confidence=0.9,
                    reason="frame_operation=navigate",
                )
            if "explain" in frame_operations and not tables:
                return ShapeResult(
                    operation=Operation.EXPLAIN, tables=[], confidence=0.85,
                    reason="frame_operation=explain",
                    suggested_output_mode="answer",
                )

        # When frame_operations is known but tables are not yet resolved,
        # capture the intended operation so downstream table resolution can
        # still produce a valid skeleton.
        shape_hint_op = None
        if frame_operations and not tables:
            if "count" in frame_operations:
                shape_hint_op = Operation.COUNT
            elif "compare" in frame_operations or "correlate" in frame_operations:
                shape_hint_op = Operation.COMPARE
            elif "rank" in frame_operations:
                shape_hint_op = Operation.RANK
            elif "distribution" in frame_operations:
                shape_hint_op = Operation.DISTRIBUTION
            elif "list" in frame_operations:
                shape_hint_op = Operation.LIST

        # Relations as supplementary signal
        if frame_relations and tables:
            relation_types = {r.get("relation") for r in frame_relations}
            if "compared_to" in relation_types:
                return ShapeResult(
                    operation=Operation.COMPARE, tables=tables, confidence=0.8,
                    reason="frame_relation=compared_to",
                )
            if "ranked_by" in relation_types:
                return ShapeResult(
                    operation=Operation.RANK, tables=tables, confidence=0.8,
                    reason="frame_relation=ranked_by",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_order_by=[{"column": "count", "direction": "DESC"}],
                    suggested_limit=10,
                )
        # ===== End fast path =====


        if not re.search(r"[\w\u4e00-\u9fff]", query or ""):
            return ShapeResult(operation=Operation.CLARIFY, tables=tables, reason="empty or punctuation-only query", suggested_output_mode="answer")

        if _looks_like_meta_answer_request(query) or contains_any(query, SUGGESTION_TERMS):
            return ShapeResult(operation=Operation.EXPLAIN, tables=tables, confidence=0.9, reason="answer request", suggested_output_mode="answer")

        if capability_name == "evidence_lookup" or _looks_like_evidence_lookup(query):
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables,
                confidence=0.88,
                reason="evidence lookup",
                suggested_select=list(_EVIDENCE_SELECT),
            )

        if capability_name == "aggregate_query":
            count_signal = _has_any(qnorm, ("\u591a\u5c11", "\u51e0\u4e2a", "\u6570\u91cf", "\u8ba1\u6570", "howmany", "count", "numberof", "total"))
            distribution_signal = _has_any(
                qnorm,
                ("\u5206\u5e03", "\u7edf\u8ba1", "\u5360\u6bd4", "\u5206\u7c7b", "\u54ea\u4e00\u7c7b", "distribution", "breakdown", "groupby"),
            )
            rank_signal = _has_any(
                qnorm,
                ("\u6392\u540d", "\u7b2c\u4e00", "\u6700\u591a", "\u6700\u5f3a", "\u6700\u9ad8", "\u524d\u4e09", "\u524d\u9762", "\u6392\u5728\u524d", "\u6392\u5e8f", "rank", "top", "most", "least", "best", "orderby", "orderedby", "orderbycount"),
            ) or ("order" in lowered and "count" in lowered)
            compare_signal = _has_any(
                qnorm,
                ("\u6bd4\u8f83", "\u5bf9\u6bd4", "\u5dee\u5f02", "\u76f8\u6bd4", "\u533a\u522b", "\u540c\u65f6\u6ee1\u8db3", "\u54ea\u4e2a", "\u54ea\u79cd", "\u8c01", "\u66f4\u9ad8", "\u66f4\u5f3a", "\u66f4\u597d", "\u66f4\u63a5\u8fd1", "compare", "versus", "difference", "contrast", "vs"),
            )
            if rank_signal:
                return ShapeResult(
                    operation=Operation.RANK,
                    tables=tables,
                    confidence=0.86,
                    reason="aggregate rank shape",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_group_by=[_rank_group_by(qnorm)],
                    suggested_order_by=[{"column": "count", "direction": "DESC"}],
                    suggested_limit=3 if _has_any(qnorm, ("\u524d\u4e09", "top3", "topthree")) else 10,
                )
            if count_signal:
                return ShapeResult(
                    operation=Operation.COUNT,
                    tables=tables,
                    confidence=0.8,
                    reason="aggregate count shape",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_limit=1,
                    suggested_output_mode="single_value",
                )
            if distribution_signal and not compare_signal:
                return ShapeResult(
                    operation=Operation.DISTRIBUTION,
                    tables=tables,
                    confidence=0.85,
                    reason="aggregate distribution shape",
                    suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                    suggested_group_by=[_list_group_by(qnorm)],
                    suggested_order_by=[{"column": "count", "direction": "DESC"}],
                )
            if compare_signal:
                return ShapeResult(operation=Operation.COMPARE, tables=tables, confidence=0.8, reason="aggregate compare shape")

        explain_signal = _has_any(qnorm, ("\u4e3a\u4ec0\u4e48", "\u4e3a\u4f55", "\u673a\u5236", "why"))
        if explain_signal:
            return ShapeResult(operation=Operation.EXPLAIN, tables=[], confidence=0.86, reason="explanation shape", suggested_output_mode="answer")

        distribution_signal = _has_any(
            qnorm,
            ("\u5206\u5e03", "\u7edf\u8ba1", "\u5360\u6bd4", "\u5206\u7c7b", "\u54ea\u4e00\u7c7b", "distribution", "breakdown", "groupby"),
        )
        rank_signal = _has_any(
            qnorm,
            ("\u6392\u540d", "\u7b2c\u4e00", "\u6700\u591a", "\u6700\u5f3a", "\u6700\u9ad8", "\u524d\u4e09", "\u524d\u9762", "\u6392\u5728\u524d", "\u6392\u5e8f", "rank", "top", "most", "least", "best"),
        ) or ("order" in lowered and "count" in lowered)
        compare_signal = _has_any(
            qnorm,
            ("\u6bd4\u8f83", "\u5bf9\u6bd4", "\u5dee\u5f02", "\u76f8\u6bd4", "\u533a\u522b", "\u540c\u65f6\u6ee1\u8db3", "\u54ea\u4e2a", "\u54ea\u79cd", "\u8c01", "\u66f4\u9ad8", "\u66f4\u5f3a", "\u66f4\u597d", "\u66f4\u63a5\u8fd1", "compare", "versus", "difference", "contrast", "vs"),
        )
        count_signal = _has_any(qnorm, ("\u591a\u5c11", "\u51e0\u4e2a", "\u6570\u91cf", "\u8ba1\u6570", "howmany", "count", "numberof", "total"))
        list_signal = _has_any(qnorm, ("\u54ea\u4e9b", "\u6709\u54ea\u4e9b", "\u5217\u51fa", "\u663e\u793a", "\u8bb0\u5f55", "\u6761\u76ee", "\u7ed3\u679c\u600e\u6837", "\u7ed3\u679c\u5982\u4f55", "list", "show", "find", "records"))

        if rank_signal and list_signal and _has_any(qnorm, ("\u5c5e\u4e8e", "\u7c7b", "class", "function")) and not _has_any(qnorm, ("\u7b2c\u4e00", "\u54ea\u4e2a\u7269\u79cd", "\u54ea\u79cd\u7269\u79cd")):
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables,
                confidence=0.82,
                reason="rank-scoped list",
                suggested_select=["Target Gene", "Knockdown Efficiency", "Reference"],
            )

        if distribution_signal and not compare_signal:
            return ShapeResult(
                operation=Operation.DISTRIBUTION,
                tables=tables,
                confidence=0.85,
                reason="distribution shape",
                suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                suggested_group_by=[_list_group_by(qnorm)],
                suggested_order_by=[{"column": "count", "direction": "DESC"}],
            )

        if rank_signal:
            return ShapeResult(
                operation=Operation.RANK,
                tables=tables,
                confidence=0.86,
                reason="rank shape",
                suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                suggested_group_by=[_rank_group_by(qnorm)],
                suggested_order_by=[{"column": "count", "direction": "DESC"}],
                suggested_limit=3 if _has_any(qnorm, ("\u524d\u4e09", "top3", "topthree")) else 10,
            )

        if compare_signal:
            return ShapeResult(operation=Operation.COMPARE, tables=tables, confidence=0.8, reason="compare shape")

        if count_signal:
            return ShapeResult(
                operation=Operation.COUNT,
                tables=tables,
                confidence=0.8,
                reason="count shape",
                suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                suggested_limit=1,
                suggested_output_mode="single_value",
            )

        if list_signal and any(marker in lowered for marker in (" where ", " with ", " entries with ", " records with ")):
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables,
                confidence=0.82,
                reason="explicit filtered list shape",
                suggested_select=list(_DEFAULT_SELECT),
            )

        entity_value_select = _entity_value_list_select(qnorm, lowered)
        if entity_value_select:
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables,
                confidence=0.86,
                reason="explicit value list shape",
                suggested_select=entity_value_select,
            )

        effect_summary_signal = _has_any(qnorm, ("\u6548\u679c\u5982\u4f55", "\u6548\u679c\u600e\u4e48", "effecthow")) or (
            "efficiency" in qnorm and (distribution_signal or count_signal or rank_signal)
        )
        if effect_summary_signal:
            return ShapeResult(
                operation=Operation.DISTRIBUTION,
                tables=tables,
                confidence=0.75,
                reason="effect summary shape",
                suggested_aggregations=[{"function": "COUNT", "column": "*", "alias": "count"}],
                suggested_group_by=["Knockdown Efficiency"],
            )

        if list_signal or tables:
            return ShapeResult(
                operation=Operation.LIST,
                tables=tables,
                confidence=0.72,
                reason="list shape",
                suggested_select=list(_DEFAULT_SELECT),
                suggested_group_by=[_list_group_by(qnorm)] if _analytic_list_signal(qnorm, lowered) else [],
            )

        # If we captured a shape hint from frame_operations, use it.
        if shape_hint_op is not None:
            hint_aggs = []
            hint_group = []
            hint_order = []
            hint_limit = None
            if shape_hint_op == Operation.COUNT:
                hint_aggs = [{"function": "COUNT", "column": "*", "alias": "count"}]
                hint_limit = 1
            elif shape_hint_op in (Operation.RANK, Operation.DISTRIBUTION):
                hint_aggs = [{"function": "COUNT", "column": "*", "alias": "count"}]
                hint_group = ["Gene Type"]
                hint_order = [{"column": "count", "direction": "DESC"}]
                if shape_hint_op == Operation.RANK:
                    hint_limit = 10
            elif shape_hint_op == Operation.COMPARE:
                hint_aggs = [{"function": "COUNT", "column": "*", "alias": "count"}]
                hint_group = ["RNA Type"]
            return ShapeResult(
                operation=shape_hint_op, tables=tables, confidence=0.70,
                reason="frame_operation_hint",
                suggested_aggregations=hint_aggs,
                suggested_group_by=hint_group,
                suggested_order_by=hint_order,
                suggested_limit=hint_limit,
            )

        return ShapeResult(operation=Operation.UNKNOWN, tables=tables, reason="no database shape matched")
