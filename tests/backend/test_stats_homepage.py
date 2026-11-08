from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from flask import Flask  # noqa: E402

from api import stats_routes  # noqa: E402


class _DummyConnection:
    """Stands in for the pooled connection; the collectors are patched."""

    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def _client():
    app = Flask(__name__)
    app.register_blueprint(stats_routes.stats_bp, url_prefix="/api")
    return app.test_client()


class HomepageStatsTests(unittest.TestCase):
    def setUp(self):
        stats_routes.STATS_CACHE.clear()
        stats_routes._WARM_STARTED = False
        self.addCleanup(stats_routes.STATS_CACHE.clear)

    def test_one_request_carries_the_three_aggregates(self):
        calls = []

        def home(conn=None):
            calls.append("home")
            return {"leftTopChartData": [], "rightBottomChartData": [], "speciesData": []}

        def pests(conn=None):
            calls.append("pests")
            return [{"name": "Lepidoptera", "value": 3}]

        def genes(conn=None):
            calls.append("genes")
            return [{"name": "RNAi", "value": 1}]

        connection = _DummyConnection()
        with patch.object(stats_routes, "get_db", return_value=connection), \
                patch.object(stats_routes, "_collect_home_stats", home), \
                patch.object(stats_routes, "_collect_pest_stats", pests), \
                patch.object(stats_routes, "_collect_gene_stats", genes):
            response = _client().get("/api/stats/homepage")

        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(set(body), {"home", "pests", "genes"})
        self.assertEqual(body["pests"], [{"name": "Lepidoptera", "value": 3}])
        # The three aggregates come from one request and one shared connection.
        self.assertEqual(calls, ["home", "pests", "genes"])
        self.assertTrue(connection.closed)

    def test_repeat_request_serves_the_cached_payload(self):
        calls = []

        def counter(name, value):
            def collect(conn=None):
                calls.append(name)
                return value
            return collect

        with patch.object(stats_routes, "get_db", return_value=_DummyConnection()), \
                patch.object(stats_routes, "_collect_home_stats", counter("home", {})), \
                patch.object(stats_routes, "_collect_pest_stats", counter("pests", [])), \
                patch.object(stats_routes, "_collect_gene_stats", counter("genes", [])):
            client = _client()
            first = client.get("/api/stats/homepage")
            second = client.get("/api/stats/homepage")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(calls, ["home", "pests", "genes"])

    def test_etag_turns_a_repeat_visit_into_304(self):
        with patch.object(stats_routes, "get_db", return_value=_DummyConnection()), \
                patch.object(stats_routes, "_collect_home_stats", lambda conn=None: {"a": 1}), \
                patch.object(stats_routes, "_collect_pest_stats", lambda conn=None: []), \
                patch.object(stats_routes, "_collect_gene_stats", lambda conn=None: []):
            client = _client()
            first = client.get("/api/stats/homepage")
            etag = first.headers.get("ETag")
            second = client.get("/api/stats/homepage", headers={"If-None-Match": etag})

        self.assertEqual(first.status_code, 200)
        self.assertTrue(etag)
        self.assertEqual(second.status_code, 304)
        # public + max-age lets the browser answer without a request.
        self.assertIn("public", first.headers.get("Cache-Control", ""))
        self.assertIn("max-age=60", first.headers.get("Cache-Control", ""))

    def test_warm_runs_once_per_process(self):
        calls = []

        def collect(conn=None):
            calls.append(1)
            return {}

        with patch.object(stats_routes, "_collect_homepage_payload", collect):
            self.assertTrue(stats_routes.warm_homepage_cache())
            self.assertFalse(stats_routes.warm_homepage_cache())
        self.assertEqual(len(calls), 1)

    def test_warm_swallows_a_database_failure(self):
        def boom(conn=None):
            raise RuntimeError("database unavailable")

        with patch.object(stats_routes, "_collect_homepage_payload", boom):
            self.assertTrue(stats_routes.warm_homepage_cache())


if __name__ == "__main__":
    unittest.main()
