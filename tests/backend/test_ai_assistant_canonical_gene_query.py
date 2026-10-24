from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.ai_assistant.catalog import EvidenceCatalog  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    BaseParams,
    CompareCountParams,
    CountByFieldValueParams,
    EffectParams,
    RowsParams,
    SingleFieldParams,
)
from services.ai_assistant.db_tools import DatabaseTools  # noqa: E402


def catalog() -> EvidenceCatalog:
    physical = {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }
    return EvidenceCatalog(table_columns=physical, strict_registry=False)


class SqliteQuery:
    def __init__(
        self,
        evidence_catalog: EvidenceCatalog,
        rows_by_table: dict[str, list[str]],
    ):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        for table, genes in rows_by_table.items():
            columns = sorted({
                spec.columns_by_table[table]
                for spec in evidence_catalog.fields.values()
                if table in spec.columns_by_table
            })
            self.connection.execute(
                f'CREATE TABLE "{table}" ('
                + ", ".join(f'"{column}" TEXT' for column in columns)
                + ")"
            )
            for index, gene in enumerate(genes, start=1):
                self.connection.execute(
                    f'INSERT INTO "{table}" '
                    '("ID", "Target Gene", "Phenotypic Result") '
                    "VALUES (?, ?, ?)",
                    (str(index), gene, "80% mortality"),
                )

    def __call__(self, sql: str, values: tuple):
        cursor = self.connection.execute(sql, values)
        return [dict(row) for row in cursor.fetchall()]


class CanonicalGeneQueryTests(unittest.TestCase):
    def test_unique_canonical_gene_filter_matches_the_same_variants_as_ranking(self):
        evidence_catalog = catalog()
        query = SqliteQuery(evidence_catalog, {
            "sigs": ["Snf7"] * 47 + ["EcR"] * 52,
            "higs": ["SNF7"] * 25,
        })
        self.addCleanup(query.connection.close)
        tools = DatabaseTools(evidence_catalog, query)

        ranking = tools.top_values(
            SingleFieldParams(field_concept="target_gene", limit=5),
            ("sigs", "higs"),
        )
        count = tools.count(
            BaseParams(scope=[{
                "field_concept": "target_gene",
                "operator": "eq",
                "value": "Snf7",
            }]),
            ("sigs", "higs"),
        )

        self.assertEqual(
            {"value": "Snf7", "count": 72},
            ranking["ranked_items"][0],
        )
        self.assertEqual(72, count["total"])

    def test_ambiguous_exact_gene_names_keep_strict_raw_value_boundaries(self):
        evidence_catalog = catalog()
        query = SqliteQuery(evidence_catalog, {
            "sigs": ["V-ATPase A"] * 3 + ["V-ATPase-a"] * 2,
        })
        self.addCleanup(query.connection.close)
        tools = DatabaseTools(evidence_catalog, query)

        ranking = tools.top_values(
            SingleFieldParams(field_concept="target_gene", limit=5),
            ("sigs",),
        )
        upper_subunit = tools.count(
            BaseParams(scope=[{
                "field_concept": "target_gene",
                "operator": "eq",
                "value": "V-ATPase A",
            }]),
            ("sigs",),
        )
        lower_subunit = tools.count(
            BaseParams(scope=[{
                "field_concept": "target_gene",
                "operator": "eq",
                "value": "V-ATPase-a",
            }]),
            ("sigs",),
        )

        self.assertEqual(
            [
                {"value": "V-ATPase A", "count": 3},
                {"value": "V-ATPase-a", "count": 2},
            ],
            ranking["ranked_items"],
        )
        self.assertEqual(3, upper_subunit["total"])
        self.assertEqual(2, lower_subunit["total"])

    def test_unmapped_gene_names_are_not_case_or_fuzzy_expanded(self):
        evidence_catalog = catalog()
        query = SqliteQuery(evidence_catalog, {
            "sigs": ["NovelGene"] * 3 + ["NOVELGENE"] * 2,
        })
        self.addCleanup(query.connection.close)
        tools = DatabaseTools(evidence_catalog, query)

        result = tools.count(
            BaseParams(scope=[{
                "field_concept": "target_gene",
                "operator": "eq",
                "value": "NovelGene",
            }]),
            ("sigs",),
        )

        self.assertEqual(3, result["total"])

    def test_all_scoped_database_routes_share_canonical_gene_filtering(self):
        evidence_catalog = catalog()
        query = SqliteQuery(evidence_catalog, {
            "sigs": ["Snf7"] * 3 + ["EcR"] * 2,
            "higs": ["SNF7"] * 2,
        })
        self.addCleanup(query.connection.close)
        tools = DatabaseTools(evidence_catalog, query)
        gene_scope = [{
            "field_concept": "target_gene",
            "operator": "eq",
            "value": "Snf7",
        }]

        rows = tools.rows(
            RowsParams(
                field_concepts=("target_gene",),
                scope=gene_scope,
                limit=20,
            ),
            ("sigs", "higs"),
        )
        effects = tools.effect(
            EffectParams(
                effect_fields=("phenotypic_result",),
                scope=gene_scope,
                limit=20,
            ),
            ("sigs", "higs"),
        )
        comparison = tools.compare_count(
            CompareCountParams(scopes=[
                gene_scope,
                [{
                    "field_concept": "target_gene",
                    "operator": "eq",
                    "value": "EcR",
                }],
            ]),
            ("sigs", "higs"),
        )
        direct_count = tools.count_by_field_value(
            CountByFieldValueParams(
                field_concept="target_gene",
                value="Snf7",
            ),
            ("sigs", "higs"),
        )

        self.assertEqual(5, rows["total_count"])
        self.assertEqual(5, rows["row_count"])
        self.assertEqual(5, effects["records_examined"])
        self.assertEqual(
            [5, 2],
            [item["total"] for item in comparison["comparisons"]],
        )
        self.assertEqual(5, direct_count["count"])


if __name__ == "__main__":
    unittest.main()
