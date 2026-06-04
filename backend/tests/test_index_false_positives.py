# -*- coding: utf-8 -*-
"""Unit tests for Plan C: word-boundary matching + gene context guard."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_indexes._common import _word_boundary_in, normalize_text, tokenize


class TestWordBoundaryIn(unittest.TestCase):
    """Layer 1: _word_boundary_in() should block substring false positives."""

    def test_exact_match(self):
        self.assertTrue(_word_boundary_in("can", "can"))

    def test_word_boundary_start(self):
        self.assertTrue(_word_boundary_in("can", "can you pull up"))

    def test_word_boundary_end(self):
        self.assertTrue(_word_boundary_in("data", "show me the data"))

    def test_word_boundary_middle(self):
        self.assertTrue(_word_boundary_in("gene", "target gene search"))

    def test_substring_rejected_candy(self):
        self.assertFalse(_word_boundary_in("can", "candy"))

    def test_substring_rejected_cancel(self):
        self.assertFalse(_word_boundary_in("can", "cancel"))

    def test_substring_rejected_err(self):
        self.assertFalse(_word_boundary_in("err", "error"))
        self.assertFalse(_word_boundary_in("err", "errors in the system"))

    def test_substring_rejected_def(self):
        self.assertFalse(_word_boundary_in("def", "default"))
        self.assertFalse(_word_boundary_in("def", "define the problem"))

    def test_substring_rejected_na(self):
        self.assertFalse(_word_boundary_in("na", "data"))
        self.assertFalse(_word_boundary_in("na", "name"))

    def test_substring_rejected_low(self):
        self.assertFalse(_word_boundary_in("low", "flow"))
        self.assertFalse(_word_boundary_in("low", "allow"))

    def test_substring_rejected_mid(self):
        self.assertFalse(_word_boundary_in("mid", "middle"))
        self.assertFalse(_word_boundary_in("mid", "amid"))

    def test_substring_rejected_not(self):
        self.assertTrue(_word_boundary_in("not", "do not show"))
        self.assertFalse(_word_boundary_in("not", "notice"))
        self.assertFalse(_word_boundary_in("not", "nothing"))

    def test_multi_word_alias(self):
        self.assertTrue(_word_boundary_in("spodoptera exigua", "sigs data for spodoptera exigua"))
        self.assertTrue(_word_boundary_in("high efficiency", "show high efficiency results"))

    def test_empty_inputs(self):
        self.assertFalse(_word_boundary_in("", "query"))
        self.assertFalse(_word_boundary_in("alias", ""))


class TestGeneIndexNoFalsePositives(unittest.TestCase):
    """Layer 1: GeneIndex.search() should not match common English words."""

    def setUp(self):
        from services.ai_indexes.gene_index import GeneIndex
        self.index = GeneIndex()

    def _find_gene(self, query, gene_name):
        results = self.index.search(query, top_k=20)
        return any(r["canonical_name"] == gene_name for r in results)

    def test_can_you_no_can_gene(self):
        # GeneIndex WILL match CaN as a whole word - CrossValidator suppresses it
        results = self.index.search("Can you pull up the SIGS data for Spodoptera exigua?", top_k=20)
        can_results = [r for r in results if r["canonical_name"] == "CaN"]
        # CaN may appear as a word match, but should not be high-confidence
        if can_results:
            self.assertLess(can_results[0]["score"], 1.0)

    def test_do_not_no_not_gene(self):
        # GeneIndex WILL match Not as a whole word - CrossValidator suppresses it
        results = self.index.search("Do not show me results", top_k=20)
        not_results = [r for r in results if r["canonical_name"] == "Not"]
        if not_results:
            self.assertLess(not_results[0]["score"], 1.0)

    def test_error_no_err_gene(self):
        self.assertFalse(self._find_gene("error in the system", "ERR"))

    def test_default_no_def_gene(self):
        self.assertFalse(self._find_gene("default value for settings", "def"))

    def test_can_gene_with_context(self):
        results = self.index.search("data for CaN gene", top_k=20)
        found = any(r["canonical_name"] == "CaN" for r in results)
        self.assertTrue(found, "CaN should match as standalone word with gene context")


class TestEntityIndexSpeciesMatch(unittest.TestCase):
    """Layer 1: EntityIndex should still find Spodoptera exigua."""

    def test_spodoptera_exigua_matches(self):
        from services.ai_indexes.entity_index import EntityIndex
        idx = EntityIndex()
        results = idx.search("SIGS data for Spodoptera exigua", top_k=5, entity_type="species")
        names = [r["canonical_name"] for r in results]
        self.assertTrue(
            any("Spodoptera exigua" in n for n in names),
            f"Spodoptera exigua should be in results, got: {names}"
        )


class TestValueIndexNoFalsePositives(unittest.TestCase):
    """Layer 1: ValueIndex substring false positive fixes."""

    def setUp(self):
        from services.ai_indexes.value_index import ValueIndex
        self.index = ValueIndex()

    def test_na_not_in_data(self):
        result = self.index.resolve("Knockdown Efficiency", "data")
        if result:
            self.assertNotEqual(result["canonical_value"], "N/A")

    def test_low_not_in_flow(self):
        result = self.index.resolve("Knockdown Efficiency", "flow")
        if result:
            self.assertNotEqual(result["canonical_value"], "Low")


class TestCrossValidatorGeneContext(unittest.TestCase):
    """Layer 2: CrossValidator only adds gene filters with gene context."""

    def _make_ctx(self, query, query_genes, llm_filters=None):
        ctx = Mock()
        ctx.query = query
        ctx.query_genes = query_genes
        ctx.llm_plan = {"filters": list(llm_filters or [])}
        ctx.bound = None
        return ctx

    def test_no_gene_context_suppresses_extraction(self):
        from services.cross_validator import CrossValidator
        cv = CrossValidator()
        ctx = self._make_ctx(
            query="Can you pull up the SIGS data for Spodoptera exigua?",
            query_genes=[{"canonical_name": "CaN", "score": 0.94}],
        )
        cv.validate(ctx)
        gene_filters = [f for f in ctx.llm_plan["filters"] if f.get("column") == "Target Gene"]
        self.assertEqual(len(gene_filters), 0)

    def test_gene_context_preserves_extraction(self):
        from services.cross_validator import CrossValidator
        cv = CrossValidator()
        ctx = self._make_ctx(
            query="Show me the CaN gene data",
            query_genes=[{"canonical_name": "CaN", "score": 0.94}],
        )
        cv.validate(ctx)
        gene_filters = [f for f in ctx.llm_plan["filters"] if f.get("column") == "Target Gene"]
        self.assertEqual(len(gene_filters), 1)
        self.assertEqual(gene_filters[0]["value"], "CaN")

    def test_rnai_keyword_activates_gene_context(self):
        from services.cross_validator import CrossValidator
        cv = CrossValidator()
        ctx = self._make_ctx(
            query="What RNAi data exists for CaN?",
            query_genes=[{"canonical_name": "CaN", "score": 0.94}],
        )
        cv.validate(ctx)
        gene_filters = [f for f in ctx.llm_plan["filters"] if f.get("column") == "Target Gene"]
        self.assertEqual(len(gene_filters), 1)

    def test_knockdown_keyword_activates_gene_context(self):
        from services.cross_validator import CrossValidator
        cv = CrossValidator()
        ctx = self._make_ctx(
            query="What is the knockdown efficiency of CaN?",
            query_genes=[{"canonical_name": "CaN", "score": 0.94}],
        )
        cv.validate(ctx)
        gene_filters = [f for f in ctx.llm_plan["filters"] if f.get("column") == "Target Gene"]
        self.assertEqual(len(gene_filters), 1)


if __name__ == "__main__":
    unittest.main()
