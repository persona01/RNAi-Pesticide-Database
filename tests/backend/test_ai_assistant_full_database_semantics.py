from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.data_exposure_policy import (  # noqa: E402
    append_visible_row_filter,
    cache_scope_suffix,
    clamp_page_size,
    visible_row_filter,
)
from services.ai_assistant.catalog import EvidenceCatalog  # noqa: E402
from services.ai_assistant.contracts import BaseParams, RowsParams  # noqa: E402
from services.ai_assistant.db_tools import DatabaseTools  # noqa: E402
from services.ai_assistant.value_candidates import ValueCandidateProvider  # noqa: E402


def catalog() -> EvidenceCatalog:
    physical = {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }
    return EvidenceCatalog(table_columns=physical, strict_registry=False)


class SqliteQuery:
    def __init__(self, evidence_catalog: EvidenceCatalog, row_count: int):
        self.calls: list[tuple[str, tuple]] = []
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        columns = sorted({
            spec.columns_by_table["sigs"]
            for spec in evidence_catalog.fields.values()
            if "sigs" in spec.columns_by_table
        })
        self.connection.execute(
            'CREATE TABLE "sigs" ('
            + ", ".join(f'"{column}" TEXT' for column in columns)
            + ")"
        )
        for index in range(1, row_count + 1):
            self.connection.execute(
                'INSERT INTO "sigs" ("ID", "Target Pest") VALUES (?, ?)',
                (str(index), "Plutella xylostella"),
            )

    def __call__(self, sql: str, values: tuple):
        self.calls.append((sql, values))
        cursor = self.connection.execute(sql, values)
        return [dict(row) for row in cursor.fetchall()]


class FullDatabaseSemanticsTests(unittest.TestCase):
    def test_data_exposure_policy_caps_output_without_defining_a_visible_fact_subset(self):
        with patch.dict(
            "os.environ",
            {
                "DATA_EXPOSURE_LOCK_ENABLED": "true",
                "DATA_EXPOSURE_ROW_CAP": "50",
            },
        ):
            clauses = ['"Target Pest" = ?']
            values = ["Plutella xylostella"]
            append_visible_row_filter(clauses, values, "sigs")

            self.assertEqual(("", ()), visible_row_filter("sigs"))
            self.assertEqual(['"Target Pest" = ?'], clauses)
            self.assertEqual(["Plutella xylostella"], values)
            self.assertEqual(50, clamp_page_size(500))
            self.assertEqual("full", cache_scope_suffix())

    def test_production_queries_use_full_fact_domain_but_cap_returned_rows(self):
        evidence_catalog = catalog()
        query = SqliteQuery(evidence_catalog, row_count=60)
        self.addCleanup(query.connection.close)
        tools = DatabaseTools(evidence_catalog, query)

        with patch.dict(
            "os.environ",
            {
                "DATA_EXPOSURE_LOCK_ENABLED": "true",
                "ASSISTANT_ANTI_EXFIL_ENABLED": "true",
                "DATA_EXPOSURE_ROW_CAP": "50",
            },
        ):
            count_result = tools.count(BaseParams(), ("sigs",))
            rows_result = tools.rows(
                RowsParams(field_concepts=("target_pest",), limit=20),
                ("sigs",),
            )

        self.assertEqual(60, count_result["total"])
        self.assertEqual(60, rows_result["total_count"])
        self.assertEqual(5, rows_result["returned_count"])
        self.assertTrue(rows_result["is_truncated"])
        self.assertFalse(any(
            '"row_id" IN (SELECT "row_id"' in sql
            for sql, _values in query.calls
        ))

    def test_production_lock_keeps_entity_index_available_for_normalization(self):
        class FakeEntityIndex:
            records = [object()]

            @staticmethod
            def search(query: str, top_k: int):
                return [{
                    "canonical_name": "Plutella xylostella",
                    "score": 0.99,
                    "matched_alias": query,
                }][:top_k]

        provider = ValueCandidateProvider(catalog(), lambda *_: [])
        provider._entity_index = FakeEntityIndex()

        with patch.dict(
            "os.environ",
            {
                "DATA_EXPOSURE_LOCK_ENABLED": "true",
                "ASSISTANT_ANTI_EXFIL_ENABLED": "true",
            },
        ):
            result = provider.search(
                "target_pest",
                "diamondback moth",
                (),
                (),
                limit=5,
            )

        self.assertEqual(
            ["Plutella xylostella"],
            [item.value for item in result.candidates],
        )

    def test_production_lock_keeps_gene_family_index_available_for_normalization(self):
        class FakeGeneRecord:
            canonical_name = "HvV-ATPase E"

            @staticmethod
            def all_terms():
                return ("HvV-ATPase E", "vATPase")

        class FakeGeneIndex:
            records = [FakeGeneRecord()]

            @staticmethod
            def search(_query: str, top_k: int):
                return []

        provider = ValueCandidateProvider(catalog(), lambda *_: [])
        provider._gene_index = FakeGeneIndex()

        with patch.dict(
            "os.environ",
            {
                "DATA_EXPOSURE_LOCK_ENABLED": "true",
                "ASSISTANT_ANTI_EXFIL_ENABLED": "true",
            },
        ):
            result = provider.search(
                "target_gene",
                "vATPase",
                (),
                (),
                limit=1,
            )

        self.assertEqual(
            ["HvV-ATPase E"],
            [item.value for item in result.candidates],
        )

    def test_production_lock_keeps_exact_gene_index_available_for_normalization(self):
        class FakeGeneIndex:
            records = [object()]

            @staticmethod
            def search(query: str, top_k: int):
                return [{
                    "canonical_name": "Snf7",
                    "score": 1.0,
                    "matched_alias": query,
                }][:top_k]

        provider = ValueCandidateProvider(catalog(), lambda *_: [])
        provider._gene_index = FakeGeneIndex()

        with patch.dict(
            "os.environ",
            {"DATA_EXPOSURE_LOCK_ENABLED": "true"},
        ):
            result = provider.search(
                "target_gene",
                "SNF7",
                (),
                (),
                limit=5,
            )

        self.assertEqual(["Snf7"], [item.value for item in result.candidates])

    def test_production_lock_keeps_value_index_available_for_normalization(self):
        evidence_catalog = catalog()
        physical_column = evidence_catalog.fields["rna_type"].columns_by_table["sigs"]

        class FakeValueIndex:
            records = [object()]

            @staticmethod
            def search(query: str, top_k: int):
                return [{
                    "canonical_value": "dsRNA",
                    "score": 1.0,
                    "matched_alias": query,
                    "column": physical_column,
                }][:top_k]

        provider = ValueCandidateProvider(evidence_catalog, lambda *_: [])
        provider._value_index = FakeValueIndex()

        with patch.dict(
            "os.environ",
            {"DATA_EXPOSURE_LOCK_ENABLED": "true"},
        ):
            result = provider.search(
                "rna_type",
                "double-stranded RNA",
                (),
                (),
                limit=5,
            )

        self.assertEqual(["dsRNA"], [item.value for item in result.candidates])

    def test_production_value_search_queries_the_full_database_domain(self):
        calls: list[tuple[str, tuple]] = []

        def query(sql: str, values: tuple):
            calls.append((sql, values))
            return []

        class EmptyEntityIndex:
            records = []

            @staticmethod
            def search(_query: str, top_k: int):
                return []

        provider = ValueCandidateProvider(catalog(), query)
        provider._entity_index = EmptyEntityIndex()

        with patch.dict(
            "os.environ",
            {
                "DATA_EXPOSURE_LOCK_ENABLED": "true",
                "ASSISTANT_ANTI_EXFIL_ENABLED": "true",
                "DATA_EXPOSURE_ROW_CAP": "50",
            },
        ):
            provider.search(
                "target_pest",
                "Plutella",
                (),
                ("sigs",),
                limit=5,
            )

        self.assertEqual(1, len(calls))
        self.assertNotIn(
            '"row_id" IN (SELECT "row_id"',
            calls[0][0],
        )


if __name__ == "__main__":
    unittest.main()
