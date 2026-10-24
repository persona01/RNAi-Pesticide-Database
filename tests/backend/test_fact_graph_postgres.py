"""Opt-in real PostgreSQL checks, confined to a rolled-back private schema.

RUN_FACT_GRAPH_POSTGRES_TESTS=1 python -m pytest -q tests/backend/test_fact_graph_postgres.py

The real-paper fixture is replayed under a test submission ID; no successful
production submission or biological ground truth is implied.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_FACT_GRAPH_POSTGRES_TESTS") != "1",
    reason="requires explicit opt-in for isolated PostgreSQL integration tests",
)


@pytest.fixture
def isolated_database():
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row
    from runtime_env import load_backend_env

    load_backend_env()
    kwargs = dict(connect_timeout=5, row_factory=dict_row,
                  options="-c statement_timeout=20000 -c lock_timeout=5000")
    dsn = os.getenv("POSTGRES_DSN", "").strip()
    if not dsn:
        kwargs.update(host=os.getenv("POSTGRES_HOST", "postgres"),
                      port=os.getenv("POSTGRES_PORT", "5432"),
                      dbname=os.getenv("POSTGRES_DB", "rnai_prod"),
                      user=os.getenv("POSTGRES_USER", "rnai_app"),
                      password=os.getenv("POSTGRES_PASSWORD", ""))
    connection = psycopg.connect(dsn, **kwargs)
    schema = "test_fact_graph_" + uuid.uuid4().hex
    try:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        connection.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
        connection.execute("CREATE TABLE downstream_reference_submissions (id BIGINT PRIMARY KEY)")
        connection.execute("INSERT INTO downstream_reference_submissions (id) VALUES (900001), (900002)")
        yield connection
    finally:
        # DDL and all test data share this outer transaction; never commit it.
        connection.rollback()
        assert connection.execute(
            "SELECT count(*) AS count FROM pg_namespace WHERE nspname = %s", (schema,)
        ).fetchone()["count"] == 0
        connection.rollback()
        connection.close()


@pytest.fixture
def real_reader_result():
    return json.loads((ROOT / "tests/fixtures/fact_graph/real_submission.input.json")
                      .read_text(encoding="utf-8"))


class SQLFailureDuringEdges:
    """Exercise an actual aborted PostgreSQL statement after prior graph writes."""
    def __init__(self, connection):
        self.connection = connection
        self.edge_inserts = 0

    def execute(self, query, params=None):
        if "INSERT INTO fact_graph_edges" in " ".join(str(query).split()):
            self.edge_inserts += 1
            if self.edge_inserts == 3:
                self.connection.execute("SELECT 1 / 0")
        return self.connection.execute(query, params)


def _real_graph(result, *, policy_version=None):
    from services.fact_graph.compiler import compile_reader_graph
    if policy_version is not None:
        result = dict(result, policy_version=policy_version)
    return compile_reader_graph(result, submission_id=900001)


def _snapshot(connection):
    """Compare all stored rows, including inactive builds and canonical data."""
    from psycopg import sql
    tables = connection.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = current_schema() "
        "AND (tablename LIKE 'fact_graph_%' OR tablename = 'canonical_entities') "
        "ORDER BY tablename"
    ).fetchall()
    return {
        row["tablename"]: connection.execute(sql.SQL(
            "SELECT row_to_json(t) AS value FROM {} t ORDER BY row_to_json(t)::text"
        ).format(sql.Identifier(row["tablename"]))).fetchall()
        for row in tables
    }


@pytest.mark.parametrize("legacy_table", [True, False])
def test_schema_metadata_migration_preserves_existing_rows(isolated_database, legacy_table):
    from backend_operator.fact_graph_repository import ensure_fact_graph_schema

    conn = isolated_database
    if legacy_table:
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
        conn.execute("""INSERT INTO fact_graph_builds VALUES
            ('legacy-build', 'submission:900001', 900001, 'pipeline', 'policy', 'schema', '{"saved":true}')""")
    else:
        ensure_fact_graph_schema(conn)
        conn.execute("""INSERT INTO fact_graph_builds VALUES
            ('existing-build', 'submission:900001', 900001, 'pipeline', 'policy', 'schema',
             '{"saved":true}', '{"retained":"metadata"}')""")

    # ctid also detects an UPDATE that writes back identical field values.
    row_query = "SELECT to_jsonb(b) AS value, ctid::text AS row_location FROM fact_graph_builds b"
    before = conn.execute(row_query).fetchall()
    constraints_query = """SELECT conname, pg_get_constraintdef(oid) AS definition
        FROM pg_constraint WHERE conrelid = 'fact_graph_builds'::regclass ORDER BY conname"""
    constraints = conn.execute(constraints_query).fetchall()
    columns_query = """SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'fact_graph_builds'
        ORDER BY ordinal_position"""
    old_columns = conn.execute(columns_query).fetchall()
    for _ in range(2):
        ensure_fact_graph_schema(conn)
        columns = conn.execute(columns_query).fetchall()
        assert (columns[:-1] if legacy_table else columns) == old_columns
        assert columns[-1] == {
            "column_name": "graph_metadata_json", "data_type": "jsonb",
            "is_nullable": "YES" if legacy_table else "NO", "column_default": None,
        }
        after = conn.execute(row_query).fetchall()
        if legacy_table:
            for row in after:
                assert "graph_metadata_json" in row["value"]
                assert row["value"].pop("graph_metadata_json") is None
        assert after == before
        assert conn.execute(constraints_query).fetchall() == constraints


def test_real_paper_replay_is_exact_and_idempotent(isolated_database, real_reader_result):
    from backend_operator.fact_graph_repository import (
        ensure_fact_graph_schema, load_published_graph, persist_fact_graph, rebuild_submission_graph,
    )
    conn = isolated_database
    ensure_fact_graph_schema(conn)
    ensure_fact_graph_schema(conn)
    graph = _real_graph(real_reader_result)
    assert graph["sources"] and len(graph["projection_refs"]) == 2
    persist_fact_graph(conn, graph)
    assert load_published_graph(conn, 900001) == graph
    before = _snapshot(conn)
    persist_fact_graph(conn, _real_graph(real_reader_result))
    assert load_published_graph(conn, 900001) == graph
    assert _snapshot(conn) == before
    assert rebuild_submission_graph(conn, 900001) == graph
    assert _snapshot(conn) == before


@pytest.mark.parametrize("new_version", [False, True])
def test_actual_sql_failure_keeps_complete_previous_publication(
    isolated_database, real_reader_result, new_version,
):
    import psycopg
    from backend_operator.fact_graph_repository import (
        ensure_fact_graph_schema, load_published_graph, persist_fact_graph,
    )
    conn = isolated_database
    ensure_fact_graph_schema(conn)
    previous = _real_graph(real_reader_result)
    persist_fact_graph(conn, previous)
    before = _snapshot(conn)
    candidate = _real_graph(real_reader_result, policy_version="test-failed-version" if new_version else None)
    failing = SQLFailureDuringEdges(conn)
    with pytest.raises(psycopg.errors.DivisionByZero):
        persist_fact_graph(failing, candidate)
    assert failing.edge_inserts == 3
    assert _snapshot(conn) == before
    assert load_published_graph(conn, 900001) == previous
    assert conn.execute("SELECT 1 AS usable").fetchone()["usable"] == 1


def test_new_policy_replaces_only_active_pointer(isolated_database, real_reader_result):
    from backend_operator.fact_graph_repository import (
        ensure_fact_graph_schema, load_published_graph, persist_fact_graph,
    )
    conn = isolated_database
    ensure_fact_graph_schema(conn)
    old = _real_graph(real_reader_result)
    new = _real_graph(real_reader_result, policy_version="test-policy-next")
    persist_fact_graph(conn, old)
    persist_fact_graph(conn, new)
    assert old["build_id"] != new["build_id"]
    assert load_published_graph(conn, 900001) == new
    assert conn.execute("SELECT count(*) AS count FROM fact_graph_publications").fetchone()["count"] == 1
    assert conn.execute("SELECT count(*) AS count FROM fact_graph_builds").fetchone()["count"] == 2
    assert conn.execute(
        "SELECT count(*) AS count FROM fact_graph_nodes WHERE build_id = %s", (old["build_id"],)
    ).fetchone()["count"] == len(old["nodes"])


def _canonical_graph(submission_id):
    """Synthetic storage case; this does not alter the real-paper fixture."""
    from services.fact_graph.schema import GraphBuilder
    builder = GraphBuilder(scope_key=f"submission:{submission_id}", submission_id=submission_id,
                           pipeline_version="test-pipeline", policy_version="test-policy", origin="reader")
    local = builder.node(f"variant:{submission_id}:synthetic", "variant", {})
    canonical = builder.node("gene:test:synthetic:taxon:test:1", "gene",
                             {"namespace": "test", "canonical_id": "synthetic", "taxon_scope": "taxon:test:1"})
    source_ids = [builder.source({
        "source_id": f"source:paper:synthetic-{page}", "source_type": "paper",
        "document_id": "synthetic-storage-case", "page": page,
        "precision": "page", "locator_status": "unverified",
    }) for page in (1, 2)]
    builder.edge(local, "VARIANT_TARGETS_GENE", canonical, context_key=local, source_ids=source_ids)
    builder.link(local, canonical, "gene", source_ids=source_ids, resolution_status="resolved")
    return builder.finish(internal_result={"schema_version": "ai-reader-entry-evidence"}, projection_refs=[])


def test_canonical_identity_and_all_sources_survive_across_builds(isolated_database):
    from backend_operator.fact_graph_repository import (
        ensure_fact_graph_schema, load_published_graph, persist_fact_graph,
    )
    conn = isolated_database
    ensure_fact_graph_schema(conn)
    graphs = [_canonical_graph(sid) for sid in (900001, 900002)]
    for graph in graphs:
        persist_fact_graph(conn, graph)
    assert conn.execute("SELECT count(*) AS count FROM canonical_entities").fetchone()["count"] == 1
    assert conn.execute("SELECT count(*) AS count FROM fact_graph_entity_links").fetchone()["count"] == 2
    assert conn.execute("SELECT count(*) AS count FROM fact_graph_edge_sources").fetchone()["count"] == 4
    assert conn.execute("SELECT count(*) AS count FROM fact_graph_sources").fetchone()["count"] == 4
    for graph in graphs:
        assert load_published_graph(conn, graph["submission_id"]) == graph
    # Replacing one build must not remove the other build's links or provenance.
    persist_fact_graph(conn, graphs[0])
    assert load_published_graph(conn, 900002) == graphs[1]


def test_database_row_mapper_persists_without_business_table_writes(isolated_database):
    from backend_operator.fact_graph_repository import ensure_fact_graph_schema, load_published_graph, persist_fact_graph
    from services.fact_graph.db_mapper import map_database_row
    conn = isolated_database
    ensure_fact_graph_schema(conn)
    graph = map_database_row("higs", {"row_id": 3, "Target Gene": "GeneA", "Pest Taxonomy ID": "7029",
                                      "Transgenic  Site": "leaf", "RNA Pesticide sequence": "AUGC"})
    persist_fact_graph(conn, graph)
    assert load_published_graph(conn, scope_key="record:higs:3") == graph
    before = _snapshot(conn)
    persist_fact_graph(conn, graph)
    assert _snapshot(conn) == before
    # The isolated schema has no business tables; successful writes can only be graph writes.
    assert conn.execute("SELECT to_regclass('higs') AS business_table").fetchone()["business_table"] is None
