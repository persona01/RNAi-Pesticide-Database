# -*- coding: utf-8 -*-
"""Stage 5: Extract gene references from the user query using GeneIndex."""

from __future__ import annotations

import logging

from .ai_indexes.gene_index import GeneIndex
from .ai_indexes.shared import get_shared_gene_index
from .pipeline_context import PipelineContext

log = logging.getLogger(__name__)

_MIN_SCORE = 0.7


class GeneExtractor:
    def __init__(self, gene_index: GeneIndex | None = None):
        self.gene_index = gene_index or get_shared_gene_index()

    def extract(self, ctx: PipelineContext) -> None:
        """Search the gene index for matches in the query.

        Results are written to ``ctx.query_genes`` as a list of dicts
        with keys: canonical_name, score, matched_alias, table_scope.
        """
        results = self.gene_index.search(ctx.query, top_k=5)
        genes = [
            {
                "canonical_name": r["canonical_name"],
                "score": r["score"],
                "matched_alias": r.get("matched_alias", ""),
                "table_scope": list(r.get("table_scope") or []),
            }
            for r in results
            if r.get("score", 0) >= _MIN_SCORE
        ]
        ctx.query_genes = genes
        if genes:
            log.info("[GeneExtractor] found %d gene(s): %s",
                     len(genes), [g["canonical_name"] for g in genes])