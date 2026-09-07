from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_indexes import entity_index, gene_index  # noqa: E402
from services.ai_indexes.entity_index import EntityIndex  # noqa: E402
from services.ai_indexes.gene_index import GeneIndex  # noqa: E402
from services.ai_indexes.value_index import ValueIndex  # noqa: E402


class CacheIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _cache(self, name: str, records: list[dict]) -> Path:
        path = self.root / name
        path.write_text(
            json.dumps(
                {
                    "built_at": "2026-06-09T00:00:00Z",
                    "normalization_available": True,
                    "records": records,
                }
            ),
            encoding="utf-8",
        )
        return path

    def test_entity_index_loads_aliases_from_cache_file(self):
        path = self._cache(
            "entities.json",
            [
                {
                    "canonical_name": "Spodoptera exigua",
                    "entity_type": "species",
                    "aliases": ["Spodoptera exigua", "甜菜夜蛾"],
                    "table_scope": ["sigs"],
                }
            ],
        )

        with patch.object(entity_index, "_CACHE_PATH", path):
            index = EntityIndex()

        self.assertEqual("Spodoptera exigua", index.search("甜菜夜蛾")[0]["canonical_name"])

    def test_entity_index_deduplicates_aliases_within_cache(self):
        path = self._cache(
            "entities.json",
            [
                {"canonical_name": "Spodoptera exigua", "aliases": ["S. exigua"]},
                {"canonical_name": "Spodoptera exigua", "aliases": ["beet armyworm"]},
            ],
        )

        with patch.object(entity_index, "_CACHE_PATH", path):
            index = EntityIndex()

        self.assertEqual("Spodoptera exigua", index.search("beet armyworm")[0]["canonical_name"])

    def test_gene_index_loads_exact_gene_from_cache_file(self):
        path = self._cache(
            "genes.json",
            [{"canonical_name": "CHS1", "aliases": ["CHS1", "chitin synthase 1"], "table_scope": ["higs"]}],
        )

        with patch.object(gene_index, "_CACHE_PATH", path):
            index = GeneIndex()

        self.assertEqual("CHS1", index.search("CHS1")[0]["canonical_name"])

    def test_gene_index_exact_search_uses_only_complete_aliases(self):
        path = self._cache(
            "genes.json",
            [{"canonical_name": "CHS1", "aliases": ["CHS1", "chitin synthase 1"], "table_scope": ["higs"]}],
        )

        with patch.object(gene_index, "_CACHE_PATH", path):
            index = GeneIndex()

        self.assertEqual("CHS1", index.exact_search("chitin synthase 1")[0]["canonical_name"])
        self.assertEqual([], index.exact_search("CHS1 fragment"))

    def test_gene_index_excludes_non_gene_cache_records(self):
        path = self._cache(
            "genes.json",
            [{"canonical_name": "1. CHS1", "aliases": ["1. CHS1"]}],
        )

        with patch.object(gene_index, "_CACHE_PATH", path):
            index = GeneIndex()

        self.assertEqual([], index.search("CHS1"))

    def test_missing_cache_produces_empty_indexes(self):
        missing = self.root / "missing.json"
        with patch.object(entity_index, "_CACHE_PATH", missing):
            entities = EntityIndex()
        with patch.object(gene_index, "_CACHE_PATH", missing):
            genes = GeneIndex()

        self.assertEqual([], entities.search("anything"))
        self.assertEqual([], genes.search("anything"))

    def test_efficiency_qualifiers_select_the_matching_field(self):
        index = ValueIndex()

        knockdown = index.search("high knockdown", top_k=2)
        phenotype = index.search("phenotype high", top_k=2)

        self.assertEqual("Knockdown Efficiency", knockdown[0]["column"])
        self.assertEqual("high knockdown", knockdown[0]["matched_alias"])
        self.assertEqual(1.0, knockdown[0]["score"])
        self.assertEqual("RNAi Efficiency on Phenotype", phenotype[0]["column"])
        self.assertEqual("phenotype high", phenotype[0]["matched_alias"])
        self.assertEqual(1.0, phenotype[0]["score"])
        self.assertEqual(
            ["Knockdown Efficiency"],
            [
                item["column"]
                for item in index.search("高敲低效率", top_k=2)
            ],
        )


if __name__ == "__main__":
    unittest.main()
