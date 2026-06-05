"""Retrieval layer backed by schema, entity, value, and query-pattern indexes."""

from __future__ import annotations

import re
from enum import Enum
from functools import lru_cache
from pathlib import Path

from .ai_indexes._common import normalize_text
from ._text_utils import compact_text
from .ai_indexes import EntityIndex, QueryPatternIndex, SchemaIndex, ValueIndex
from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_gene_index,
    get_shared_query_pattern_index,
    get_shared_schema_index,
    get_shared_value_index,
)
from .capability_router import CapabilityRouter
from .pipeline_context import PipelineContext
from .query_surface import normalize_query_surface
from .trusted_slot_binder import IndexCandidate


class IntentRoute(str, Enum):
    QUERY = "database_query"
    NAVIGATE = "navigate"
    HELP = "product_help"
    ANSWER = "answer"


_ROOT = Path(__file__).resolve().parents[2]
_HELP_DOC_PATH = _ROOT / "outer_reference" / "RAGdictionary" / "text-to-structure.md"




_PRODUCT_HELP_TERMS = (
    "\u5982\u4f55\u68c0\u7d22\u6570\u636e",
    "\u5982\u4f55\u4e0b\u8f7d\u6570\u636e",
    "\u68c0\u7d22\u6570\u636e",
    "\u4e0b\u8f7d\u6570\u636e",
    "\u4e0b\u8f7d",
    "\u5bfc\u51fa",
    "\u641c\u7d22",
    "\u6d4f\u89c8",
    "\u5e2e\u52a9",
    "\u4f7f\u7528\u8bf4\u660e",
    "how to search",
    "how to download",
    "search data",
    "download data",
    "export",
    "browse",
    "help",
    "usage",
    "\u600e\u4e48\u4e0b\u8f7d",
    "\u4e0b\u8f7d\u65b9\u5f0f",
    "\u5bfc\u51fa\u65b9\u5f0f",
    "\u5bfc\u51fa\u7ed3\u679c",
    "csv",
    "xlsx",
    "\u683c\u5f0f",
    "\u5168\u90e8",
    "\u6ca1\u6709\u7ed3\u679c",
    "\u7b5b\u9009\u540e\u6ca1\u6709\u7ed3\u679c",
    "\u7ed3\u679c\u5f88\u591a",
    "\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
    "\u54ea\u4e9b\u95ee\u9898\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
)


_EFFICIENCY_CONTEXT_TERMS = frozenset({
    "efficiency", "knockdown", "silencing", "interference",
    "efficacy", "rna", "rnai", "phenotype",
    "效率", "沉默", "干扰", "表型",
})


def _table_hints(query: str) -> list[str]:
    lowered = str(query or "").lower()
    explicit = [table for table in ("sigs", "higs", "migs", "vigs", "others") if table in lowered]
    if (
        "all tables" in lowered
        or "all delivery tables" in lowered
        or "across all tables" in lowered
        or "across all delivery tables" in lowered
        or "other tables" in lowered
    ):
        return ["sigs", "higs", "migs", "vigs", "others"]
    return explicit


def _has_efficiency_context(query, value):
    q = (query or "").lower()
    v = (value or "").lower()
    idx = q.find(v)
    if idx < 0:
        return False
    start = max(0, idx - 30)
    end = min(len(q), idx + len(v) + 30)
    window = q[start:end]
    return any(term in window for term in _EFFICIENCY_CONTEXT_TERMS)


def _alias_matches_query(query: str, alias: str) -> bool:
    alias_norm = normalize_text(alias)
    if not alias_norm:
        return False
    query_norm = normalize_text(query)
    if not query_norm:
        return False
    if len(alias_norm) <= 3 or "/" in alias_norm:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(alias_norm)}(?![a-z0-9])", query_norm))
    return alias_norm in query_norm




@lru_cache(maxsize=1)
def _load_help_reference() -> str:
    if not _HELP_DOC_PATH.exists():
        return ""
    try:
        return _HELP_DOC_PATH.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _is_product_help_query(query: str) -> bool:
    query_norm = compact_text(query)
    if not query_norm:
        return False
    return any(compact_text(term) in query_norm for term in _PRODUCT_HELP_TERMS)


def _is_meta_answer_query(query: str) -> bool:
    query_norm = compact_text(query)
    if not query_norm:
        return False
    return any(
        compact_text(term) in query_norm
        for term in (
            "\u4f60\u80fd\u56de\u7b54\u4ec0\u4e48",
            "\u4f60\u53ef\u4ee5\u56de\u7b54\u4ec0\u4e48",
            "\u4f60\u80fd\u505a\u4ec0\u4e48",
            "\u4f60\u80fd\u5e2e\u6211\u505a\u4ec0\u4e48",
            "what can you answer",
            "what can you help with",
            "what can you do",
            "what do you support",
            "\u4e3a\u4ec0\u4e48\u53ea\u8fd4\u56de\u4e86",
            "\u4e3a\u4ec0\u4e48\u53ea\u6709\u4e00\u4e2a",
            "\u4e3a\u4ec0\u4e48\u6ca1\u6709\u66f4\u591a",
        )
    )


class HybridRetriever:
    def __init__(
        self,
        schema_index: SchemaIndex | None = None,
        entity_index: EntityIndex | None = None,
        value_index: ValueIndex | None = None,
        gene_index=None,
        query_pattern_index: QueryPatternIndex | None = None,
    ):
        self.schema_index = schema_index or get_shared_schema_index()
        self.entity_index = entity_index or get_shared_entity_index()
        self.value_index = value_index or get_shared_value_index()
        self.gene_index = gene_index or get_shared_gene_index()
        self.query_pattern_index = query_pattern_index or get_shared_query_pattern_index()

    def route_intent(self, query: str):
        decision = CapabilityRouter().decide(query)
        mapping = {
            "product_help": IntentRoute.HELP,
            "frontend_navigation": IntentRoute.NAVIGATE,
            "database_query": IntentRoute.QUERY,
            "concept_answer": IntentRoute.ANSWER,
            "ambiguous_capability": IntentRoute.ANSWER,
        }
        return mapping.get(decision.capability, IntentRoute.ANSWER), {
            "capability_decision": decision,
        }

    def extract_hints(self, query: str, include_patterns: bool = True):
        surface = normalize_query_surface(query)
        hint_query = surface.hint_text
        lowered = hint_query.lower()
        table_hints = _table_hints(hint_query)
        schema_matches = self.schema_index.search(hint_query, top_k=12)
        entity_hints = self.entity_index.extract_hints(hint_query)
        gene_candidates = self.gene_index.search(hint_query, top_k=8)
        pattern_candidates = self.query_pattern_index.search(hint_query, top_k=5) if include_patterns else []
        value_mappings = []

        for candidate in self.value_index.search(hint_query, top_k=12):
            column = candidate["column"]
            if column == "*":
                continue
            if not _alias_matches_query(hint_query, str(candidate.get("matched_alias") or candidate.get("canonical_value") or "")):
                continue
            value_mappings.append({"column": column, "value": candidate["canonical_value"], "matched_alias": candidate.get("matched_alias")})

        for canonical in ("High", "Medium", "Low"):
            if canonical.lower() in lowered and _has_efficiency_context(hint_query, canonical):
                if not any(item["value"] == canonical for item in value_mappings):
                    value_mappings.append({"column": "Knockdown Efficiency", "value": canonical})

        index_candidates = []
        for item in schema_matches:
            index_candidates.append(IndexCandidate("schema_index", str(item.get("matched_alias") or item.get("column") or ""), matched_field=item.get("column"), table_scope=[item.get("table")] if item.get("table") and item.get("table") != "*" else [], raw_score=float(item.get("score") or 0.0)).__dict__)
        for item in entity_hints.get("species_candidates", []) or []:
            index_candidates.append(IndexCandidate("entity_index", str(item.get("matched_alias") or item.get("canonical_name") or ""), candidate_value=item.get("canonical_name"), raw_score=float(item.get("score") or 0.0), provenance={"entity_type": item.get("entity_type"), "source": item.get("source")}).__dict__)
        for item in gene_candidates:
            index_candidates.append(IndexCandidate("gene_index", str(item.get("matched_alias") or item.get("canonical_name") or ""), matched_field="Target Gene", candidate_value=item.get("canonical_name"), table_scope=list(item.get("table_scope") or []), raw_score=float(item.get("score") or 0.0)).__dict__)
        for item in value_mappings:
            index_candidates.append(IndexCandidate("value_index", str(item.get("matched_alias") or item.get("value") or ""), matched_field=item.get("column"), candidate_value=item.get("value"), raw_score=float(item.get("score") or 0.9)).__dict__)

        return {
            "table_hints": table_hints,
            "schema_matches": schema_matches,
            "entity_hints": entity_hints,
            "gene_candidates": gene_candidates,
            "pattern_candidates": pattern_candidates,
            "value_mappings": value_mappings,
            "index_candidates": index_candidates,
            "query_surface": surface.to_metadata(),
        }

    def extract_ctx(self, query: str, include_patterns: bool = True) -> PipelineContext:
        """Convenience wrapper that returns a PipelineContext instead of a dict."""
        hints = self.extract_hints(query, include_patterns=include_patterns)
        return PipelineContext.from_hints(query, hints)

    def retrieve(self, query: str, intent: IntentRoute, hints: dict, *, ctx: PipelineContext | None = None):
        table_columns = self.schema_index.table_columns
        # PipelineContext takes precedence when provided.
        if ctx is not None:
            schema_matches = ctx.retrieval.schema_matches or self.schema_index.search(query, top_k=12)
            entity_hints = ctx.retrieval.entity_hints or self.entity_index.extract_hints(query)
            gene_candidates = ctx.retrieval.gene_candidates or self.gene_index.search(query, top_k=8)
            pattern_candidates = list(ctx.retrieval.pattern_candidates)
            value_mappings = ctx.retrieval.value_mappings or self.value_index.search(query, top_k=12)
        else:
            schema_matches = hints.get("schema_matches") or self.schema_index.search(query, top_k=12)
            entity_hints = hints.get("entity_hints") or self.entity_index.extract_hints(query)
            gene_candidates = hints.get("gene_candidates") or self.gene_index.search(query, top_k=8)
            pattern_candidates = hints.get("pattern_candidates") or []
            value_mappings = hints.get("value_mappings") or self.value_index.search(query, top_k=12)
        if intent == IntentRoute.QUERY and not pattern_candidates:
            pattern_candidates = self.query_pattern_index.search(query, top_k=5, intent=intent.value)

        context = {
            "schema_fields": [
                {"table": table, "columns": columns}
                for table, columns in table_columns.items()
            ],
            "schema_matches": schema_matches,
            "entity_hints": entity_hints,
            "gene_candidates": gene_candidates,
            "pattern_candidates": pattern_candidates,
            "value_mappings": value_mappings,
            "frontend_actions": [
                {"action": "open_table", "route": route}
                for route in ("sigs", "higs", "migs", "vigs", "others")
            ],
        }
        if intent == IntentRoute.HELP:
            context["help_reference"] = _load_help_reference()
        return context
