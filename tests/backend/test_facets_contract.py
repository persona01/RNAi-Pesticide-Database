from __future__ import annotations

import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

from flask import Flask


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from api import data_routes  # noqa: E402
from services.facet_query import (  # noqa: E402
    build_facet_sql,
    facet_columns,
    fetch_facets,
    select_facet_columns,
)


COLUMNS = [
    "row_id",
    "ID",
    "Target Pest",
    "Pest Order",
    "Pest Developmental Stage",
    "RNA Type",
    "RNA Pesticide sequence",
    "mRNA Sequence",
    "MFE Secondary Structure",
    "Centroid Secondary Structure",
    "Gene Type",
    "Knockdown Efficiency",
    "Reference",
]


class FakeConnection:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.executed = []
        self.closed = False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        return self

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


def build_app():
    app = Flask(__name__)
    app.register_blueprint(data_routes.data_bp, url_prefix="/api")
    return app


@contextmanager
def patched_route(fetch_mock):
    with patch.object(data_routes, "get_db", return_value=FakeConnection()), \
            patch.object(data_routes, "get_table_columns", return_value=COLUMNS), \
            patch.object(data_routes, "get_table_data_version", return_value="1:0:9"), \
            patch.object(data_routes, "fetch_facets", fetch_mock):
        yield


class FacetColumnSelectionTests(unittest.TestCase):
    def test_only_filterable_columns_are_exposed(self):
        columns = facet_columns("sigs", COLUMNS)

        self.assertIn("Pest Order", columns)
        self.assertIn("RNA Type", columns)
        self.assertNotIn("row_id", columns)
        # Long free-text columns are never dropdown options.
        self.assertNotIn("MFE Secondary Structure", columns)
        self.assertNotIn("Centroid Secondary Structure", columns)
        self.assertNotIn("RNA Pesticide sequence", columns)

    def test_unknown_and_unfilterable_columns_are_ignored(self):
        kept, ignored, truncated = select_facet_columns(
            "sigs",
            COLUMNS,
            ["Pest Order", "MFE Secondary Structure", "NotAColumn", "Pest Order"],
        )

        self.assertEqual(kept, ["Pest Order"])
        self.assertEqual(ignored, ["MFE Secondary Structure", "NotAColumn"])
        self.assertEqual(truncated, [])

    def test_column_count_is_capped(self):
        kept, _ignored, truncated = select_facet_columns(
            "sigs",
            COLUMNS,
            ["Pest Order", "Pest Developmental Stage", "RNA Type", "Gene Type"],
            max_columns=2,
        )

        self.assertEqual(kept, ["Pest Order", "Pest Developmental Stage"])
        self.assertEqual(truncated, ["RNA Type", "Gene Type"])


class FacetSqlTests(unittest.TestCase):
    def test_one_statement_covers_every_column(self):
        sql, params = build_facet_sql("sigs", ["Pest Order", "RNA Type"], value_limit=50)

        self.assertEqual(sql.count("UNION ALL"), 1)
        self.assertEqual(sql.count("LIMIT %s"), 2)
        self.assertEqual(params, [50, 50])
        self.assertIn('"Pest Order"', sql)
        self.assertIn("'Pest Order'", sql)

    def test_empty_selection_builds_no_statement(self):
        self.assertEqual(build_facet_sql("sigs", []), ("", []))

    def test_literals_and_identifiers_are_escaped(self):
        sql, _params = build_facet_sql("sigs", ["O'Brien"], value_limit=10)

        self.assertIn("'O''Brien'", sql)
        self.assertIn('"O\'Brien"', sql)

    def test_fetch_facets_groups_rows_by_column(self):
        connection = FakeConnection(
            rows=[
                {"column_name": "Pest Order", "value": "Lepidoptera", "count": 12},
                {"column_name": "Pest Order", "value": "Hemiptera", "count": 7},
                {"column_name": "RNA Type", "value": "dsRNA", "count": 30},
            ]
        )

        facets = fetch_facets(connection, "sigs", ["Pest Order", "RNA Type"])

        self.assertEqual(
            facets["Pest Order"],
            [
                {"value": "Lepidoptera", "count": 12},
                {"value": "Hemiptera", "count": 7},
            ],
        )
        self.assertEqual(facets["RNA Type"], [{"value": "dsRNA", "count": 30}])
        self.assertEqual(len(connection.executed), 1)

    def test_fetch_facets_keeps_requested_columns_without_values(self):
        connection = FakeConnection(rows=[])

        facets = fetch_facets(connection, "sigs", ["Pest Order", "RNA Type"])

        self.assertEqual(facets, {"Pest Order": [], "RNA Type": []})


class FacetRouteTests(unittest.TestCase):
    def setUp(self):
        data_routes._FACET_CACHE.clear()
        self.client = build_app().test_client()

    def test_route_queries_only_filterable_columns(self):
        fetch_mock = MagicMock(return_value={"Pest Order": []})
        with patched_route(fetch_mock):
            response = self.client.get(
                "/api/sigs/facets",
                query_string={
                    "columns": "Pest Order,MFE Secondary Structure,Centroid Secondary Structure"
                },
            )

        self.assertEqual(response.status_code, 200)
        fetch_mock.assert_called_once()
        _conn, table, columns = fetch_mock.call_args.args
        self.assertEqual(table, "sigs")
        self.assertEqual(columns, ["Pest Order"])
        self.assertEqual(response.json["data"], {"Pest Order": []})

    def test_route_returns_empty_payload_when_nothing_is_filterable(self):
        fetch_mock = MagicMock(return_value={})
        with patched_route(fetch_mock):
            response = self.client.get(
                "/api/sigs/facets", query_string={"columns": "MFE Secondary Structure"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"], {})
        fetch_mock.assert_not_called()

    def test_route_rejects_unknown_tables(self):
        response = self.client.get("/api/not-a-table/facets", query_string={"columns": "ID"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
