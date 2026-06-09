# -*- coding: utf-8 -*-
"""Tests for PostgreSQL-backed GeneIndex and EntityIndex."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_conn_for_genes(genes_by_table: dict[str, list[tuple]]):
    conn = MagicMock()
    def execute_fn(query, params=None):
        mock_result = MagicMock()
        for table_name, rows in genes_by_table.items():
            if f'"{table_name}"' in query:
                mock_result.fetchall.return_value = rows
                return mock_result
        mock_result.fetchall.return_value = []
        return mock_result
    conn.execute = execute_fn
    return conn


def _make_mock_conn_for_species(species_rows: list[tuple], order_rows: list[tuple]):
    conn = MagicMock()
    def execute_fn(query, params=None):
        mock_result = MagicMock()
        if '"Target Pest"' in query:
            mock_result.fetchall.return_value = species_rows
        elif '"Pest Order"' in query:
            mock_result.fetchall.return_value = order_rows
        else:
            mock_result.fetchall.return_value = []
        return mock_result
    conn.execute = execute_fn
    return conn


class _EnvGuard:
    """Context manager to temporarily set/unset an env var."""
    def __init__(self, key, value=""):
        self.key = key
        self.value = value
        self._old = None
    def __enter__(self):
        self._old = os.environ.get(self.key)
        os.environ[self.key] = self.value
        return self
    def __exit__(self, *args):
        if self._old is None:
            os.environ.pop(self.key, None)
        else:
            os.environ[self.key] = self._old


# ===========================================================================
# GeneIndex tests
# ===========================================================================

class TestGeneIndexDbExtract(unittest.TestCase):

    @patch("services.ai_indexes.gene_index.VALID_TABLES", {"sigs", "higs"})
    @patch("services.ai_indexes.gene_index.get_db")
    def test_extracts_genes_from_db(self, mock_get_db):
        from services.ai_indexes.gene_index import GeneIndex

        conn = _make_mock_conn_for_genes({
            "sigs": [("v-ATPase",), ("CaN",)],
            "higs": [("CYP6CM1",), ("CaN",)],
        })
        mock_get_db.return_value = conn

        idx = GeneIndex()
        names = [r.canonical_name for r in idx.records]
        self.assertIn("v-ATPase", names)
        self.assertIn("CaN", names)
        self.assertIn("CYP6CM1", names)

        can_record = next(r for r in idx.records if r.canonical_name == "CaN")
        self.assertIn("sigs", can_record.table_scope)
        self.assertIn("higs", can_record.table_scope)

    @patch("services.ai_indexes.gene_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.gene_index.get_db")
    def test_empty_db_returns_empty_index(self, mock_get_db):
        from services.ai_indexes.gene_index import GeneIndex
        conn = _make_mock_conn_for_genes({"sigs": []})
        mock_get_db.return_value = conn
        idx = GeneIndex()
        self.assertEqual(len(idx.records), 0)

    @patch("services.ai_indexes.gene_index.get_db", side_effect=Exception("connection refused"))
    def test_db_failure_returns_empty_index(self, mock_get_db):
        from services.ai_indexes.gene_index import GeneIndex
        idx = GeneIndex()
        self.assertEqual(len(idx.records), 0)

    @patch("services.ai_indexes.gene_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.gene_index.get_db")
    def test_search_exact_match(self, mock_get_db):
        """GeneIndex.search matches when query appears as word boundary in alias."""
        from services.ai_indexes.gene_index import GeneIndex

        conn = _make_mock_conn_for_genes({"sigs": [("v-ATPase",), ("Cytochrome P450",)]})
        mock_get_db.return_value = conn

        idx = GeneIndex()
        # Exact match
        results = idx.search("v-ATPase", top_k=5)
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["canonical_name"], "v-ATPase")

        # Substring: query contains alias as whole word
        results = idx.search("show me v-ATPase data", top_k=5)
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["canonical_name"], "v-ATPase")


class TestGeneIndexFiltering(unittest.TestCase):

    def test_filter_helpers_drop_merge_and_numbered_artifacts(self):
        from services.ai_indexes.gene_filters import should_exclude_gene_record

        self.assertTrue(should_exclude_gene_record("ACT+SHR"))
        self.assertTrue(should_exclude_gene_record("BdCrz / BdCrzR"))
        self.assertTrue(should_exclude_gene_record("(1)Transformer"))
        self.assertTrue(should_exclude_gene_record("3)"))
        self.assertFalse(should_exclude_gene_record("CaN"))
        self.assertFalse(should_exclude_gene_record("C/EBP"))
        self.assertFalse(should_exclude_gene_record("14-3-3ζ"))

    def test_filter_helpers_drop_only_high_risk_short_terms(self):
        from services.ai_indexes.gene_filters import should_exclude_gene_record

        excluded = [
            "v",
            "s",
            "q",
            "o",
            "f",
            "12",
            "AK",
            "PI",
            "CP",
            "PK",
            "Sh",
            "hb",
            "sk",
            "vg",
        ]
        kept = [
            "v-ATPase",
            "AKT",
            "PI3K",
            "C/EBP",
            "14-3-3ζ",
            "vacuolar ATPase",
        ]

        for term in excluded:
            self.assertTrue(should_exclude_gene_record(term), term)
            self.assertTrue(should_exclude_gene_record(f"({term})"), term)

        for term in kept:
            self.assertFalse(should_exclude_gene_record(term), term)


# ===========================================================================
# EntityIndex tests
# ===========================================================================

class TestEntityIndexDbExtract(unittest.TestCase):

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json", return_value={})
    @patch("services.ai_indexes.entity_index.get_db")
    def test_extracts_species_and_orders(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(
            species_rows=[("Spodoptera exigua",), ("Bemisia tabaci",)],
            order_rows=[("Lepidoptera",), ("Hemiptera",)],
        )
        mock_get_db.return_value = conn

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()

        species = [r.canonical_name for r in idx.records if r.entity_type == "species"]
        orders = [r.canonical_name for r in idx.records if r.entity_type == "pest_order"]

        self.assertIn("Spodoptera exigua", species)
        self.assertIn("Bemisia tabaci", species)
        self.assertIn("Lepidoptera", orders)
        self.assertIn("Hemiptera", orders)

    @patch("services.ai_indexes.entity_index._load_json", return_value={})
    @patch("services.ai_indexes.entity_index.get_db", side_effect=Exception("db down"))
    def test_db_failure_graceful(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex
        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        self.assertEqual(len(idx.records), 0)


class TestEntityIndexAliasMerge(unittest.TestCase):

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json")
    @patch("services.ai_indexes.entity_index.get_db")
    def test_chinese_aliases_merged(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(
            species_rows=[("Helicoverpa armigera",)],
            order_rows=[("Lepidoptera",)],
        )
        mock_get_db.return_value = conn
        mock_load_json.return_value = {
            "Helicoverpa armigera": {
                "tax_id": "29058",
                "synonyms": ["Heliothis armigera"],
                "common_names_en": ["cotton bollworm"],
                "common_names_zh": ["棉铃虫"],
            }
        }

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        record = next(r for r in idx.records if r.canonical_name == "Helicoverpa armigera")

        self.assertIn("棉铃虫", record.aliases)
        self.assertIn("cotton bollworm", record.aliases)
        self.assertIn("Heliothis armigera", record.aliases)
        self.assertEqual(record.taxonomy_id, "29058")

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json")
    @patch("services.ai_indexes.entity_index.get_db")
    def test_dedup_across_db_and_cache(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(
            species_rows=[("Bemisia tabaci",)],
            order_rows=[],
        )
        mock_get_db.return_value = conn
        mock_load_json.return_value = {
            "Bemisia tabaci": {
                "common_names_en": ["whitefly"],
                "common_names_zh": ["烟粉虱"],
            }
        }

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        matching = [r for r in idx.records if r.canonical_name == "Bemisia tabaci"]
        self.assertEqual(len(matching), 1)

        record = matching[0]
        self.assertIn("whitefly", record.aliases)
        self.assertIn("烟粉虱", record.aliases)


class TestEntityIndexSearch(unittest.TestCase):

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json")
    @patch("services.ai_indexes.entity_index.get_db")
    def test_species_search(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(
            species_rows=[("Spodoptera exigua",)],
            order_rows=[],
        )
        mock_get_db.return_value = conn
        mock_load_json.return_value = {
            "Spodoptera exigua": {
                "common_names_en": ["beet armyworm"],
                "common_names_zh": ["甜菜夜蛾"],
            }
        }

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        results = idx.search("SIGS data for Spodoptera exigua", top_k=5, entity_type="species")
        names = [r["canonical_name"] for r in results]
        self.assertTrue(
            any("Spodoptera exigua" in n for n in names),
            f"Spodoptera exigua should be in results, got: {names}",
        )

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json")
    @patch("services.ai_indexes.entity_index.get_db")
    def test_chinese_name_search(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(
            species_rows=[("Helicoverpa armigera",)],
            order_rows=[],
        )
        mock_get_db.return_value = conn
        mock_load_json.return_value = {
            "Helicoverpa armigera": {
                "common_names_zh": ["棉铃虫"],
            }
        }

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        results = idx.search("棉铃虫", top_k=5, entity_type="species")
        names = [r["canonical_name"] for r in results]
        self.assertTrue(
            any("Helicoverpa armigera" in n for n in names),
            f"Helicoverpa armigera should match via Chinese name, got: {names}",
        )

    @patch("services.ai_indexes.entity_index.VALID_TABLES", {"sigs"})
    @patch("services.ai_indexes.entity_index._load_json", return_value={})
    @patch("services.ai_indexes.entity_index.get_db")
    def test_extract_hints_order_candidates(self, mock_get_db, mock_load_json):
        from services.ai_indexes.entity_index import EntityIndex

        conn = _make_mock_conn_for_species(species_rows=[], order_rows=[])
        mock_get_db.return_value = conn

        with _EnvGuard("ENTITY_INDEX_REFRESH_FROM_DB", ""):
            idx = EntityIndex()
        hints = idx.extract_hints("Show all data for Lepidoptera")
        order_names = [c["canonical_name"] for c in hints.get("order_candidates", [])]
        self.assertIn("Lepidoptera", order_names)


# ===========================================================================
# NCBI fetch_aliases tests
# ===========================================================================

class TestNcbiFetchAliases(unittest.TestCase):

    def test_parse_synonyms_and_common_names(self):
        from backend_operator.ncbi_maintenance import NcbiEutilsClient

        client = NcbiEutilsClient.__new__(NcbiEutilsClient)
        client.cache = None
        client.limiter = MagicMock()
        client.params = {}

        import xml.etree.ElementTree as ET
        xml_str = """
        <TaxaSet>
          <Taxon>
            <TaxId>7108</TaxId>
            <ScientificName>Spodoptera frugiperda</ScientificName>
            <OtherNames>
              <Synonym>Laphygma frugiperda</Synonym>
              <Synonym>Spodoptera frugiperda</Synonym>
              <CommonName>fall armyworm</CommonName>
            </OtherNames>
          </Taxon>
        </TaxaSet>
        """
        client._request_xml = MagicMock(return_value=ET.fromstring(xml_str))

        result = client.fetch_aliases("7108")
        self.assertIsNotNone(result)
        self.assertIn("Laphygma frugiperda", result["synonyms"])
        self.assertIn("fall armyworm", result["common_names"])

    def test_none_on_failure(self):
        from backend_operator.ncbi_maintenance import NcbiEutilsClient

        client = NcbiEutilsClient.__new__(NcbiEutilsClient)
        client.cache = None
        client.limiter = MagicMock()
        client.params = {}
        client._request_xml = MagicMock(return_value=None)

        result = client.fetch_aliases("99999")
        self.assertIsNone(result)

    def test_none_on_empty_taxid(self):
        from backend_operator.ncbi_maintenance import NcbiEutilsClient

        client = NcbiEutilsClient.__new__(NcbiEutilsClient)
        client.cache = None
        result = client.fetch_aliases("")
        self.assertIsNone(result)


# ===========================================================================
# GBIF fetch_chinese_names tests
# ===========================================================================

class TestGbifFetchChineseNames(unittest.TestCase):

    def test_returns_chinese_names(self):
        from backend_operator.ncbi_maintenance import fetch_chinese_names_gbif

        session = MagicMock()
        match_resp = MagicMock()
        match_resp.status_code = 200
        match_resp.json.return_value = {"usageKey": 7108}
        vern_resp = MagicMock()
        vern_resp.status_code = 200
        vern_resp.json.return_value = {
            "results": [
                {"vernacularName": "草地贪夜蛾"},
                {"vernacularName": "秋粘虫"},
            ]
        }
        session.get = MagicMock(side_effect=[match_resp, vern_resp])

        result = fetch_chinese_names_gbif("Spodoptera frugiperda", session=session)
        self.assertIn("草地贪夜蛾", result)
        self.assertIn("秋粘虫", result)

    def test_returns_empty_on_no_usage_key(self):
        from backend_operator.ncbi_maintenance import fetch_chinese_names_gbif

        session = MagicMock()
        match_resp = MagicMock()
        match_resp.status_code = 200
        match_resp.json.return_value = {"usageKey": None}
        session.get = MagicMock(return_value=match_resp)

        result = fetch_chinese_names_gbif("Unknown species", session=session)
        self.assertEqual(result, [])

    def test_returns_empty_on_api_error(self):
        from backend_operator.ncbi_maintenance import fetch_chinese_names_gbif

        session = MagicMock()
        match_resp = MagicMock()
        match_resp.status_code = 500
        session.get = MagicMock(return_value=match_resp)

        result = fetch_chinese_names_gbif("Spodoptera frugiperda", session=session)
        self.assertEqual(result, [])


# ===========================================================================
# Existing tests (unchanged)
# ===========================================================================

class TestWordBoundaryIn(unittest.TestCase):
    def test_exact_match(self):
        from services.ai_indexes._common import _word_boundary_in
        self.assertTrue(_word_boundary_in("can", "can"))
    def test_word_boundary_start(self):
        from services.ai_indexes._common import _word_boundary_in
        self.assertTrue(_word_boundary_in("can", "can you pull up"))
    def test_substring_rejected_candy(self):
        from services.ai_indexes._common import _word_boundary_in
        self.assertFalse(_word_boundary_in("can", "candy"))
    def test_multi_word_alias(self):
        from services.ai_indexes._common import _word_boundary_in
        self.assertTrue(_word_boundary_in("spodoptera exigua", "sigs data for spodoptera exigua"))
    def test_empty_inputs(self):
        from services.ai_indexes._common import _word_boundary_in
        self.assertFalse(_word_boundary_in("", "query"))
        self.assertFalse(_word_boundary_in("alias", ""))


class TestValueIndexNoFalsePositives(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
