"""Exercise publication rollback on a real transactional SQLite connection.

PostgreSQL parameter markers, advisory locking and ADD COLUMN IF NOT EXISTS are
adapted. Missing columns are actually added; constraints and data writes execute.
PostgreSQL-specific snapshot reads are covered by the PostgreSQL integration test.
"""
from __future__ import annotations

import copy
import json
import re
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from backend_operator.fact_graph_repository import ensure_fact_graph_schema, persist_fact_graph
from services.fact_graph.compiler import compile_reader_graph
from services.fact_graph.schema import build_identity


class SQLiteConnection:
    def __init__(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("CREATE TABLE downstream_reference_submissions(id BIGINT PRIMARY KEY)")
        self.connection.execute("INSERT INTO downstream_reference_submissions VALUES(17)")
        self.connection.commit()
        self.fail_at_edge = None
        self.edge_inserts = 0
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append(sql)
        if "pg_advisory_xact_lock" in sql:
            return self.connection.execute("SELECT 1")
        addition = re.fullmatch(
            r"ALTER TABLE (\w+) ADD COLUMN IF NOT EXISTS (\w+) (.+)",
            " ".join(sql.split()), re.IGNORECASE,
        )
        if addition:
            table, column, definition = addition.groups()
            columns = self.connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            if any(row[1].lower() == column.lower() for row in columns):
                return self.connection.execute("SELECT 1")
            sql = f'ALTER TABLE "{table}" ADD COLUMN "{column}" {definition}'
        if "INSERT INTO fact_graph_edges(" in sql:
            self.edge_inserts += 1
            if self.edge_inserts == self.fail_at_edge:
                raise RuntimeError("injected edge insertion failure")
        return self.connection.execute(sql.replace("%s", "?"), params or ())


def graph_fixture():
    record = {"Target Gene": "Snf7", "Target Pest": "Example pest", "Pest Taxonomy ID": "123", "RNA Pesticide sequence": "ATGC"}
    internal = {
        "schema_version": "ai-reader-entry-evidence", "pipeline_version": "ai-reader-pipeline",
        "policy_version": "ai-reader-policy", "document_id": "sha256:" + "a" * 64,
        "entries": [{"entry_id": "entry-1", "target_genes": ["Snf7"], "rna_sequence": "ATGC", "sequence_status": "reported_exact"}],
        "evidence_variants": [{"entry_id": "entry-1", "evidence_variant_id": "variant-1", "category": "sigs", "record": record, "source_pages": [2, 3]}],
        "db_projections": [{"projection_id": "projection-1", "entry_id": "entry-1", "evidence_variant_id": "variant-1", "category": "sigs", "record": record}],
    }
    return compile_reader_graph(internal, submission_id=17)


class FactGraphSchemaMigrationTests(unittest.TestCase):
    def test_legacy_table_adds_nullable_metadata_without_updating_existing_rows(self):
        conn = SQLiteConnection()
        self.addCleanup(conn.connection.close)
        conn.execute("""CREATE TABLE fact_graph_builds (
            build_id TEXT PRIMARY KEY,
            scope_key TEXT NOT NULL,
            submission_id BIGINT REFERENCES downstream_reference_submissions(id) ON DELETE CASCADE,
            pipeline_version TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            graph_schema_version TEXT NOT NULL,
            internal_result_json JSONB NOT NULL,
            UNIQUE(scope_key, pipeline_version, policy_version, graph_schema_version),
            UNIQUE(scope_key, build_id)
        )""")
        conn.execute("INSERT INTO fact_graph_builds VALUES (%s, %s, %s, %s, %s, %s, %s)",
                     ("legacy-build", "submission:17", 17, "pipeline", "policy", "schema", '{"saved":true}'))
        before = conn.connection.execute("SELECT * FROM fact_graph_builds").fetchall()
        old_columns = conn.connection.execute("PRAGMA table_info(fact_graph_builds)").fetchall()
        changes = conn.connection.total_changes
        for _ in range(2):
            ensure_fact_graph_schema(conn)
            columns = conn.connection.execute("PRAGMA table_info(fact_graph_builds)").fetchall()
            self.assertEqual(old_columns, columns[:-1])
            self.assertEqual(("graph_metadata_json", "JSONB", 0, None), columns[-1][1:5])
            self.assertEqual([row + (None,) for row in before],
                             conn.connection.execute("SELECT * FROM fact_graph_builds").fetchall())
            self.assertEqual(changes, conn.connection.total_changes)

    def test_existing_metadata_and_new_table_not_null_are_preserved(self):
        conn = SQLiteConnection()
        self.addCleanup(conn.connection.close)
        ensure_fact_graph_schema(conn)
        persist_fact_graph(conn, graph_fixture())
        before = conn.connection.execute("SELECT * FROM fact_graph_builds").fetchall()
        changes = conn.connection.total_changes
        for _ in range(2):
            ensure_fact_graph_schema(conn)
            columns = conn.connection.execute("PRAGMA table_info(fact_graph_builds)").fetchall()
            metadata = next(row for row in columns if row[1] == "graph_metadata_json")
            self.assertEqual(("JSONB", 1, None), metadata[2:5])
            self.assertEqual(before, conn.connection.execute("SELECT * FROM fact_graph_builds").fetchall())
            self.assertEqual(changes, conn.connection.total_changes)


class FactGraphRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.conn = SQLiteConnection()
        self.addCleanup(self.conn.connection.close)
        ensure_fact_graph_schema(self.conn)
        self.conn.connection.commit()
        self.graph = graph_fixture()

    def snapshot(self):
        tables = ("fact_graph_builds", "fact_graph_publications", "fact_graph_nodes", "fact_graph_edges", "fact_graph_sources", "fact_graph_edge_sources", "canonical_entities", "fact_graph_entity_links")
        return {table: sorted(self.conn.connection.execute(f"SELECT * FROM {table}").fetchall()) for table in tables}

    def test_repeated_build_is_idempotent_and_preserves_all_sources(self):
        persist_fact_graph(self.conn, self.graph)
        before = self.snapshot()
        persist_fact_graph(self.conn, self.graph)
        self.assertEqual(before, self.snapshot())
        count = self.conn.connection.execute("SELECT COUNT(*) FROM fact_graph_edge_sources").fetchone()[0]
        self.assertEqual(sum(len(set(e["source_ids"])) for e in self.graph["edges"]), count)
        stored = self.conn.connection.execute("SELECT internal_result_json FROM fact_graph_builds").fetchone()[0]
        self.assertEqual(self.graph["internal_result"], json.loads(stored))

    def test_failure_restores_previous_snapshot_even_if_caller_commits(self):
        persist_fact_graph(self.conn, self.graph)
        self.conn.connection.commit()
        before = self.snapshot()
        revised = copy.deepcopy(self.graph)
        revised["nodes"][0]["payload"]["new_field"] = "must roll back"
        self.conn.fail_at_edge = self.conn.edge_inserts + 2
        with self.assertRaisesRegex(RuntimeError, "injected"):
            persist_fact_graph(self.conn, revised)
        self.conn.connection.commit()
        self.assertEqual(before, self.snapshot())

    def test_new_version_retains_history_and_switches_active_pointer(self):
        persist_fact_graph(self.conn, self.graph)
        revised = copy.deepcopy(self.graph)
        revised["policy_version"] = "policy-next"
        revised["build_id"] = build_identity(revised["scope_key"], revised["pipeline_version"], revised["policy_version"])
        persist_fact_graph(self.conn, revised)
        self.assertEqual(2, self.conn.connection.execute("SELECT COUNT(*) FROM fact_graph_builds").fetchone()[0])
        self.assertEqual(revised["build_id"], self.conn.connection.execute("SELECT build_id FROM fact_graph_publications").fetchone()[0])

    def test_rejected_graph_performs_no_writes(self):
        self.graph["edges"][0]["source_ids"] = ["missing-source"]
        before = len(self.conn.calls)
        with self.assertRaises(ValueError):
            persist_fact_graph(self.conn, self.graph)
        self.assertEqual(before, len(self.conn.calls))

    def test_does_not_commit_outer_transaction(self):
        self.conn.connection.execute("BEGIN")
        persist_fact_graph(self.conn, self.graph)
        self.conn.connection.rollback()
        self.assertEqual(0, self.conn.connection.execute("SELECT COUNT(*) FROM fact_graph_builds").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
