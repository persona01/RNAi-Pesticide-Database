from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.ai_indexes.gene_index import GeneRecord  # noqa: E402
from services.ai_assistant.catalog import EFFECT_FIELDS, EvidenceCatalog  # noqa: E402
from services.ai_assistant.contracts import SingleFieldParams, TextSearchParams  # noqa: E402
from services.ai_assistant.db_tools import DatabaseTools  # noqa: E402
from services.ai_assistant.sql_templates import (  # noqa: E402
    CompiledFilters,
    select_text_field_matches,
)
from services.ai_assistant.value_candidates import ValueCandidateProvider  # noqa: E402


def catalog() -> EvidenceCatalog:
    physical = {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }
    return EvidenceCatalog(table_columns=physical, strict_registry=False)


class FakeGeneIndex:
    def __init__(self, names: list[str]):
        self.records = [GeneRecord(canonical_name=name, aliases=[name]) for name in names]

    def exact_search(self, query: str, top_k: int = 8):
        matches = [
            {
                "canonical_name": item.canonical_name,
                "aliases": item.aliases,
                "score": 1.0,
                "matched_alias": item.canonical_name,
            }
            for item in self.records
            if item.canonical_name.casefold() == query.casefold()
        ]
        return matches[:top_k]

    def search(self, query: str, top_k: int = 8):
        return self.exact_search(query, top_k=top_k)


class QuerySemanticRegressionTests(unittest.TestCase):
    def test_gene_family_candidates_are_complete_even_when_display_limit_is_small(self):
        provider = ValueCandidateProvider(catalog(), lambda *_: [])
        provider._gene_index = FakeGeneIndex([
            "vATPase",
            "AvV-ATPase A",
            "HvV-ATPase E",
            "SiV-ATPaseB",
            "unrelated gene",
        ])

        result = provider.search(
            "target_gene",
            "vATPase",
            (),
            (),
            limit=2,
        )

        self.assertEqual(
            {"vATPase", "AvV-ATPase A"},
            {item.value for item in result.candidates},
        )
        self.assertEqual(
            {"vATPase", "AvV-ATPase A", "HvV-ATPase E", "SiV-ATPaseB"},
            {item.value for item in result.canonical_candidates},
        )

    def test_gene_type_distribution_splits_comma_and_semicolon_labels(self):
        rows = iter([
            [
                {"value": "metabolic enzyme, ion channel", "count": 2},
                {"value": "ion channel; receptor", "count": 1},
            ],
        ])
        tools = DatabaseTools(catalog(), lambda *_: next(rows))

        result = tools.value_distribution(
            SingleFieldParams(field_concept="gene_type", limit=10),
            ("sigs",),
        )

        self.assertEqual(
            [
                {"value": "ion channel", "count": 3, "share": 0.5},
                {"value": "metabolic enzyme", "count": 2, "share": 1 / 3},
                {"value": "receptor", "count": 1, "share": 1 / 6},
            ],
            result["distribution_items"],
        )

    def test_target_gene_is_canonicalized_before_distribution_totals(self):
        index = FakeGeneIndex(["Snf7"])
        index.records[0].aliases.append("SNF7")
        rows = iter([
            [{"value": "Snf7", "count": 47}],
            [{"value": "SNF7", "count": 25}],
        ])
        with patch("services.ai_assistant.db_tools.get_shared_gene_index", return_value=index):
            result = DatabaseTools(catalog(), lambda *_: next(rows)).value_distribution(
                SingleFieldParams(field_concept="target_gene", limit=10),
                ("sigs", "higs"),
            )

        self.assertEqual(
            [{"value": "Snf7", "count": 72, "share": 1.0}],
            result["distribution_items"],
        )

    def test_text_search_matches_normalized_tokens_in_either_phrase_order(self):
        def query(sql, _values):
            if "COUNT(*) AS count" in sql:
                return [{"count": 1}]
            return [{
                "id": "RNAI_SIGS_00001",
                "phenotypic_result": "Mortality increased by 80 percent.",
            }]

        result = DatabaseTools(catalog(), query).text(
            TextSearchParams(
                field_concepts=("phenotypic_result",),
                query="increase in mortality",
                limit=10,
            ),
            ("sigs",),
        )

        self.assertEqual(1, result["total_count"])
        self.assertEqual(
            ["phenotypic_result"],
            result["rows"][0]["matched_fields"],
        )

    def test_text_search_uses_contains_patterns_for_every_meaningful_token(self):
        sql, values = select_text_field_matches(
            "sigs",
            (("Phenotypic Result", "phenotypic_result"),),
            ("Phenotypic Result",),
            CompiledFilters(),
            "field trial evidence",
            20,
        )

        self.assertIn("LIKE", sql)
        self.assertNotIn('"Phenotypic Result" = ?', sql)
        self.assertIn("%field%", values)
        self.assertIn("%trial%", values)
        self.assertNotIn("%evidence%", values)

    def test_catalog_effect_source_sets_cover_lc50_and_supported_effect_fields(self):
        current = catalog()

        self.assertEqual(
            {"dosage", "notes", "phenotypic_result", "relative_mrna_level"},
            set(current.fields_for_domains(
                ("lc50_evidence",),
                capability="text_search",
            )),
        )
        self.assertEqual(
            set(EFFECT_FIELDS),
            set(current.fields_for_domains(
                ("effect_evidence",),
                capability="effect",
            )),
        )


if __name__ == "__main__":
    unittest.main()
