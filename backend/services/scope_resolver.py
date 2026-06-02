"""Resolve the database table scope independently of entity recognition."""

from __future__ import annotations

from dataclasses import dataclass, field

from config import VALID_TABLES
from .lexical_rules import (
    CROSS_METHOD_TERMS,
    DEFAULT_RESEARCH_TABLES,
    EVIDENCE_SCOPE_TERMS,
    METHOD_SCOPE_TERMS,
    contains_any,
    ordered_research_tables,
)


@dataclass
class ScopeResolution:
    tables: list[str] = field(default_factory=list)
    reason: str = ""
    confidence: float = 0.0
    provenance: list[dict] = field(default_factory=list)
    needs_clarification: bool = False


class ScopeResolver:
    """Choose table scope from research-method constraints, not pest entities."""

    def resolve(self, query: str, hints: dict | None = None) -> ScopeResolution:
        hints = hints or {}
        hinted = [
            str(table).strip().lower()
            for table in hints.get("table_hints", [])
            if str(table).strip().lower() in VALID_TABLES
        ]
        if hinted:
            return ScopeResolution(
                tables=ordered_research_tables(hinted),
                reason="inherited_or_explicit_table_scope",
                confidence=1.0,
                provenance=[{"source": "table_hints", "value": ordered_research_tables(hinted)}],
            )

        matched = [
            table
            for table, terms in METHOD_SCOPE_TERMS.items()
            if contains_any(query, terms)
        ]
        if matched:
            return ScopeResolution(
                tables=ordered_research_tables(matched),
                reason="explicit_rnai_method_scope",
                confidence=0.98,
                provenance=[{"source": "method_terms", "value": ordered_research_tables(matched)}],
            )

        lowered = str(query or "").lower()
        entity_hints = hints.get("entity_hints", {})
        has_pest = bool(entity_hints.get("species_candidates") or entity_hints.get("order_candidates"))
        if has_pest and contains_any(query, CROSS_METHOD_TERMS):
            return ScopeResolution(
                tables=list(DEFAULT_RESEARCH_TABLES),
                reason="cross_method_rnai_research",
                confidence=0.95,
                provenance=[{"source": "domain_scope_rule", "value": "all_rnai_method_tables"}],
            )

        if contains_any(query, EVIDENCE_SCOPE_TERMS) and contains_any(
            query,
            ("dsRNA", "siRNA", "RNAi", "knockdown", "silencing", "CHS1", "target gene", "靶基因", "靶标基因"),
        ):
            return ScopeResolution(
                tables=list(DEFAULT_RESEARCH_TABLES),
                reason="evidence_lookup_scope",
                confidence=0.88,
                provenance=[{"source": "evidence_scope_rule", "value": "all_rnai_method_tables"}],
            )

        # Path A: RNAi method term alone (without pest entity) implies all tables.
        if contains_any(query, CROSS_METHOD_TERMS):
            return ScopeResolution(
                tables=list(DEFAULT_RESEARCH_TABLES),
                reason="method_term_implies_all_tables",
                confidence=0.85,
                provenance=[{"source": "cross_method_terms", "value": "all_rnai_method_tables"}],
            )

        # Path B: Reverse-lookup from index_candidates table_scope.
        index_candidates = hints.get("index_candidates") or []
        candidate_tables: set[str] = set()
        for candidate in index_candidates:
            for table in candidate.get("table_scope") or []:
                if str(table).strip().lower() in VALID_TABLES:
                    candidate_tables.add(str(table).strip().lower())
        if candidate_tables:
            resolved = ordered_research_tables(sorted(candidate_tables))
            return ScopeResolution(
                tables=resolved,
                reason="index_candidate_table_scope",
                confidence=0.80,
                provenance=[{"source": "index_candidates", "value": resolved}],
            )

        # Path C: Generic data-access terms imply all tables.
        _GENERIC_DATA_TERMS = (
            "records", "record", "database", "all entries", "entries",
            "species", "all data", "all records", "all species",
            "记录", "数据库", "所有", "物种",
        )
        if contains_any(query, _GENERIC_DATA_TERMS):
            return ScopeResolution(
                tables=list(DEFAULT_RESEARCH_TABLES),
                reason="generic_data_access",
                confidence=0.70,
                provenance=[{"source": "generic_terms", "value": "all_rnai_method_tables"}],
            )

        return ScopeResolution()
