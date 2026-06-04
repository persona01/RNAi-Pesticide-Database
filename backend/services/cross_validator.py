# -*- coding: utf-8 -*-
"""Stage 7a: Cross-validator — reconcile LLM plan filters with index extractions.

Priority: query extraction (GeneExtractor / TrustedSlotBinder) wins over LLM.
"""

from __future__ import annotations

import logging

from .ai_indexes._common import tokenize
from .ai_indexes._common import tokenize
from .ai_indexes._common import tokenize
from .ai_indexes._common import tokenize
from .pipeline_context import PipelineContext

log = logging.getLogger(__name__)

_GENE_CONTEXT_KEYWORDS = frozenset({
    "gene", "target", "silencing", "rnai", "sirna", "dsrna", "mrna",
    "grna", "shrna", "knockdown", "expression", "transcript",
})


class CrossValidator:
    """Validate and reconcile LLM-generated plan against trusted extractions."""

    @staticmethod
    def _has_gene_context(query: str) -> bool:
        """Return True when the query contains gene-related keywords."""
        tokens = set(tokenize(query))
        return bool(tokens & _GENE_CONTEXT_KEYWORDS)

    @staticmethod
    def _has_gene_context(query: str) -> bool:
        """Return True when the query contains gene-related keywords."""
        tokens = set(tokenize(query))
        return bool(tokens & _GENE_CONTEXT_KEYWORDS)

    @staticmethod
    def _has_gene_context(query: str) -> bool:
        """Return True when the query contains gene-related keywords."""
        tokens = set(tokenize(query))
        return bool(tokens & _GENE_CONTEXT_KEYWORDS)

    @staticmethod
    def _has_gene_context(query: str) -> bool:
        """Return True when the query contains gene-related keywords."""
        tokens = set(tokenize(query))
        return bool(tokens & _GENE_CONTEXT_KEYWORDS)

    def validate(self, ctx: PipelineContext) -> None:
        """Cross-validate ctx.llm_plan in-place.

        - Gene filters: ctx.query_genes override LLM-generated gene filters.
        - Pest filters: ctx.bound.trusted_species override LLM-generated pest filters.
        - Adds _confidence and _source metadata to each filter (harmless downstream).
        """
        if not ctx.llm_plan:
            return

        filters = list(ctx.llm_plan.get("filters") or [])
        if not filters and not ctx.query_genes and not (ctx.bound and getattr(ctx.bound, "trusted_species", None)):
            return

        # Separate filters by column type
        gene_filters = []
        pest_filters = []
        other_filters = []
        for f in filters:
            col = str(f.get("column", "")).strip()
            if col == "Target Gene":
                gene_filters.append(f)
            elif col == "Target Pest":
                pest_filters.append(f)
            else:
                other_filters.append(f)

        # Gene reconciliation: query extraction wins
        if ctx.query_genes and self._has_gene_context(ctx.query):
            for g in ctx.query_genes:
                other_filters.append({
                    "column": "Target Gene",
                    "operator": "=",
                    "value": g["canonical_name"],
                    "_confidence": g.get("score", 0.8),
                    "_source": "query_extraction",
                })
            if gene_filters:
                log.info("[CrossValidator] replaced %d LLM gene filter(s) with %d extraction(s)",
                         len(gene_filters), len(ctx.query_genes))
        else:
            # No gene context or no extraction
            if ctx.query_genes and not self._has_gene_context(ctx.query):
                log.info("[CrossValidator] suppressed %d gene extraction(s) - no gene context",
                         len(ctx.query_genes))
            # No extraction — keep LLM gene filters with source tag
            for f in gene_filters:
                f.setdefault("_confidence", 0.6)
                f.setdefault("_source", "llm_generation")
                other_filters.append(f)

        # Pest reconciliation: bound_slots wins
        trusted_species = []
        if ctx.bound and hasattr(ctx.bound, "trusted_species"):
            trusted_species = list(ctx.bound.trusted_species or [])

        if trusted_species:
            best = trusted_species[0]
            other_filters.append({
                "column": "Target Pest",
                "operator": "=",
                "value": best.get("canonical_name", ""),
                "_confidence": 1.0,
                "_source": "bound_slots",
            })
            if pest_filters:
                log.info("[CrossValidator] replaced %d LLM pest filter(s) with bound_slots",
                         len(pest_filters))
        else:
            # No bound species — keep LLM pest filters
            for f in pest_filters:
                f.setdefault("_confidence", 0.6)
                f.setdefault("_source", "llm_generation")
                other_filters.append(f)

        ctx.llm_plan["filters"] = other_filters