"""Data-association graph integration in a rolled-back PostgreSQL schema."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_FACT_GRAPH_POSTGRES_TESTS") != "1",
    reason="requires opt-in for isolated PostgreSQL integration",
)


def test_published_graph_reseed_and_step_match_mock_graph():
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row
    from runtime_env import load_backend_env
    from backend_operator.fact_graph_repository import ensure_fact_graph_schema, persist_fact_graph
    from services.data_association.contracts import EvidenceQueryIntent, EvidenceWorkspace
    from services.data_association.graph_query import GraphQueryTool
    from services.data_association.providers import MockGraphProvider, PublishedGraphProvider
    from services.fact_graph.compiler import compile_reader_graph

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
        connection.execute("INSERT INTO downstream_reference_submissions VALUES (900001)")
        ensure_fact_graph_schema(connection)
        internal = json.loads((ROOT / "tests/fixtures/fact_graph/real_submission.input.json").read_text(encoding="utf-8"))
        graph = compile_reader_graph(internal, submission_id=900001)
        persist_fact_graph(connection, graph)
        document = next(n["node_id"] for n in graph["nodes"] if n["node_type"] == "document")
        for provider, anchor in (
            (MockGraphProvider(), "document:1"),
            (PublishedGraphProvider(connection, authorized_submission_ids=(900001,)), document),
        ):
            query = EvidenceQueryIntent(
                intent_id="qi:reseed", run_id="association:test",
                anchor_refs=[{"object_type": "document", "object_id": anchor}],
                path_template_id="entry_to_variants_v1", target_type="evidence_variant", limit=1,
            )
            tool = GraphQueryTool(provider)
            first = tool.execute(query)
            assert first.status == "ok" and first.evidence_units[0].source_details
            workspace = EvidenceWorkspace(
                workspace_id="workspace:association:test", run_id=query.run_id, root_document_id=anchor,
            ).append(first, query)
            stepped = tool.execute(
                query.model_copy(update={"intent_id": "qi:step", "strategy": "step"}),
                workspace=workspace,
            )
            assert stepped.status == "ok"
            assert stepped.total_count == first.total_count
            assert stepped.evidence_units[0].subject_ref == first.evidence_units[0].subject_ref
            assert stepped.evidence_units[0].source_details == first.evidence_units[0].source_details
    finally:
        connection.rollback()
        assert connection.execute("SELECT count(*) AS n FROM pg_namespace WHERE nspname=%s", (schema,)).fetchone()["n"] == 0
        connection.rollback()
        connection.close()
