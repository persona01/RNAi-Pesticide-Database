"""Versioned Fact Graph snapshots; callers own the publication transaction.

No business RNAi table is modified. All reads of current facts go through the
publication pointer so retained historical builds never leak into active facts.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _decode(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def ensure_fact_graph_schema(conn) -> None:
    """Idempotent PostgreSQL migration, without taking ownership of commit."""
    statements = (
        """CREATE TABLE IF NOT EXISTS fact_graph_builds (
            build_id TEXT PRIMARY KEY,
            scope_key TEXT NOT NULL,
            submission_id BIGINT REFERENCES downstream_reference_submissions(id) ON DELETE CASCADE,
            pipeline_version TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            graph_schema_version TEXT NOT NULL,
            internal_result_json JSONB NOT NULL,
            graph_metadata_json JSONB NOT NULL,
            UNIQUE(scope_key, pipeline_version, policy_version, graph_schema_version),
            UNIQUE(scope_key, build_id)
        )""",
        # Legacy builds retain NULL metadata; only newly created tables require it.
        "ALTER TABLE fact_graph_builds ADD COLUMN IF NOT EXISTS graph_metadata_json JSONB",
        """CREATE TABLE IF NOT EXISTS fact_graph_publications (
            scope_key TEXT PRIMARY KEY,
            build_id TEXT NOT NULL,
            FOREIGN KEY(scope_key, build_id) REFERENCES fact_graph_builds(scope_key, build_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS fact_graph_nodes (
            build_id TEXT NOT NULL REFERENCES fact_graph_builds(build_id) ON DELETE CASCADE,
            node_id TEXT NOT NULL,
            node_type TEXT NOT NULL,
            payload_json JSONB NOT NULL,
            PRIMARY KEY(build_id, node_id)
        )""",
        """CREATE TABLE IF NOT EXISTS fact_graph_sources (
            build_id TEXT NOT NULL REFERENCES fact_graph_builds(build_id) ON DELETE CASCADE,
            source_id TEXT NOT NULL,
            locator_json JSONB NOT NULL,
            PRIMARY KEY(build_id, source_id)
        )""",
        """CREATE TABLE IF NOT EXISTS fact_graph_edges (
            build_id TEXT NOT NULL REFERENCES fact_graph_builds(build_id) ON DELETE CASCADE,
            edge_id TEXT NOT NULL,
            subject_id TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object_id TEXT NOT NULL,
            context_key TEXT NOT NULL,
            payload_json JSONB NOT NULL,
            PRIMARY KEY(build_id, edge_id),
            UNIQUE(build_id, subject_id, predicate, object_id, context_key),
            FOREIGN KEY(build_id, subject_id) REFERENCES fact_graph_nodes(build_id, node_id),
            FOREIGN KEY(build_id, object_id) REFERENCES fact_graph_nodes(build_id, node_id)
        )""",
        """CREATE TABLE IF NOT EXISTS fact_graph_edge_sources (
            build_id TEXT NOT NULL,
            edge_id TEXT NOT NULL,
            source_id TEXT NOT NULL,
            PRIMARY KEY(build_id, edge_id, source_id),
            FOREIGN KEY(build_id, edge_id) REFERENCES fact_graph_edges(build_id, edge_id) ON DELETE CASCADE,
            FOREIGN KEY(build_id, source_id) REFERENCES fact_graph_sources(build_id, source_id)
        )""",
        """CREATE TABLE IF NOT EXISTS canonical_entities (
            canonical_id TEXT PRIMARY KEY,
            entity_type TEXT NOT NULL,
            payload_json JSONB NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS fact_graph_entity_links (
            build_id TEXT NOT NULL REFERENCES fact_graph_builds(build_id) ON DELETE CASCADE,
            local_id TEXT NOT NULL,
            canonical_id TEXT NOT NULL REFERENCES canonical_entities(canonical_id),
            entity_type TEXT NOT NULL,
            payload_json JSONB NOT NULL,
            PRIMARY KEY(build_id, local_id, canonical_id, entity_type),
            FOREIGN KEY(build_id, local_id) REFERENCES fact_graph_nodes(build_id, node_id)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_fact_graph_edges_object ON fact_graph_edges(build_id, object_id, predicate)",
        "CREATE INDEX IF NOT EXISTS idx_fact_graph_links_canonical ON fact_graph_entity_links(canonical_id)",
    )
    for statement in statements:
        conn.execute(statement)


def _identities(items, key: str) -> set[str]:
    values = [str(item.get(key) or "") for item in items]
    if any(not value.strip() for value in values) or len(values) != len(set(values)):
        raise ValueError(f"missing or duplicate {key}")
    return set(values)


def _validate_graph(graph: Mapping[str, Any]) -> None:
    from services.fact_graph.schema import validate_graph

    validate_graph(graph)
    for key in ("build_id", "scope_key", "pipeline_version", "policy_version", "graph_schema_version"):
        if not graph.get(key):
            raise ValueError(f"graph requires {key}")
    if graph.get("submission_id") is not None and not isinstance(graph.get("internal_result"), Mapping):
        raise ValueError("graph requires internal_result for reproducible rebuilding")
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    node_ids = _identities(nodes, "node_id")
    source_ids = _identities(graph.get("sources") or [], "source_id")
    _identities(edges, "edge_id")
    edge_keys = set()
    for edge in edges:
        if edge.get("subject_id") not in node_ids or edge.get("object_id") not in node_ids:
            raise ValueError("edge references unknown node")
        if not set(edge.get("source_ids") or []).issubset(source_ids):
            raise ValueError("edge references unknown source")
        key = (edge["subject_id"], edge["predicate"], edge["object_id"], edge.get("context_key") or "")
        if key in edge_keys:
            raise ValueError("duplicate graph edge identity")
        edge_keys.add(key)
    canonical_ids = {n["node_id"] for n in nodes if n["node_type"] in {"gene", "taxon", "rna", "rna_sequence"}}
    for link in graph.get("entity_links") or []:
        if link.get("local_id") not in node_ids or link.get("canonical_id") not in canonical_ids:
            raise ValueError("entity link references unknown local or canonical node")


def persist_fact_graph(conn, graph: Mapping[str, Any]) -> None:
    """Replace one version and publish atomically, leaving commit to the caller.

    A savepoint restores the previous snapshot and pointer even when a caller
    handles the error and later commits unrelated work in the outer transaction.
    The submission lock serializes concurrent compilers across version keys.
    """
    _validate_graph(graph)
    build_id = graph["build_id"]
    conn.execute("SAVEPOINT fact_graph_publish")
    try:
        # Scope locks also protect DB-row builds, which have no submission row.
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (graph["scope_key"],))
        conn.execute(
            """INSERT INTO fact_graph_builds (
                build_id, scope_key, submission_id, pipeline_version, policy_version,
                graph_schema_version, internal_result_json, graph_metadata_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT(build_id) DO UPDATE SET internal_result_json = EXCLUDED.internal_result_json,
                graph_metadata_json = EXCLUDED.graph_metadata_json""",
            (build_id, graph["scope_key"], graph.get("submission_id"), graph["pipeline_version"], graph["policy_version"],
             graph["graph_schema_version"], _json(graph.get("internal_result") or {}),
             _json({key: value for key, value in graph.items()
                    if key not in {"nodes", "edges", "sources", "entity_links", "internal_result"}})),
        )
        for table in ("fact_graph_edge_sources", "fact_graph_entity_links", "fact_graph_edges", "fact_graph_sources", "fact_graph_nodes"):
            conn.execute(f"DELETE FROM {table} WHERE build_id = %s", (build_id,))
        for node in graph.get("nodes") or []:
            conn.execute(
                "INSERT INTO fact_graph_nodes(build_id, node_id, node_type, payload_json) VALUES (%s, %s, %s, %s)",
                (build_id, node["node_id"], node["node_type"], _json(node.get("payload") or {})),
            )
            if node["node_type"] in {"gene", "taxon", "rna", "rna_sequence"}:
                conn.execute(
                    """INSERT INTO canonical_entities(canonical_id, entity_type, payload_json)
                    VALUES (%s, %s, %s) ON CONFLICT(canonical_id) DO NOTHING""",
                    (node["node_id"], node["node_type"], _json(node.get("payload") or {})),
                )
        for source in graph.get("sources") or []:
            conn.execute(
                "INSERT INTO fact_graph_sources(build_id, source_id, locator_json) VALUES (%s, %s, %s)",
                (build_id, source["source_id"], _json(source)),
            )
        for edge in graph.get("edges") or []:
            conn.execute(
                """INSERT INTO fact_graph_edges(build_id, edge_id, subject_id, predicate, object_id, context_key, payload_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (build_id, edge["edge_id"], edge["subject_id"], edge["predicate"], edge["object_id"],
                 edge.get("context_key") or "", _json(edge.get("payload") or {})),
            )
            for source_id in sorted(set(edge.get("source_ids") or [])):
                conn.execute(
                    "INSERT INTO fact_graph_edge_sources(build_id, edge_id, source_id) VALUES (%s, %s, %s)",
                    (build_id, edge["edge_id"], source_id),
                )
        for link in graph.get("entity_links") or []:
            conn.execute(
                """INSERT INTO fact_graph_entity_links(build_id, local_id, canonical_id, entity_type, payload_json)
                VALUES (%s, %s, %s, %s, %s)""",
                (build_id, link["local_id"], link["canonical_id"], link["entity_type"], _json(link.get("payload") or {})),
            )
        conn.execute(
            """INSERT INTO fact_graph_publications(scope_key, build_id) VALUES (%s, %s)
            ON CONFLICT(scope_key) DO UPDATE SET build_id = EXCLUDED.build_id""",
            (graph["scope_key"], build_id),
        )
        conn.execute("RELEASE SAVEPOINT fact_graph_publish")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT fact_graph_publish")
        conn.execute("RELEASE SAVEPOINT fact_graph_publish")
        raise


def load_published_graph(conn, submission_id: int | None = None, *, scope_key: str | None = None) -> dict[str, Any] | None:
    """Read a consistent snapshot in one SQL statement, even under READ COMMITTED."""
    # A single join returns the JSON snapshot's independent collections as JSON
    # aggregates and prevents publication changing between multiple child reads.
    row = conn.execute(
        """SELECT b.*,
        (SELECT COALESCE(json_agg(n ORDER BY n.node_id), '[]') FROM fact_graph_nodes n WHERE n.build_id=b.build_id) AS nodes_json,
        (SELECT COALESCE(json_agg(e ORDER BY e.edge_id), '[]') FROM fact_graph_edges e WHERE e.build_id=b.build_id) AS edges_json,
        (SELECT COALESCE(json_agg(s ORDER BY s.source_id), '[]') FROM fact_graph_sources s WHERE s.build_id=b.build_id) AS sources_json,
        (SELECT COALESCE(json_agg(es ORDER BY es.edge_id, es.source_id), '[]') FROM fact_graph_edge_sources es WHERE es.build_id=b.build_id) AS edge_sources_json,
        (SELECT COALESCE(json_agg(l ORDER BY l.local_id, l.canonical_id, l.entity_type), '[]') FROM fact_graph_entity_links l WHERE l.build_id=b.build_id) AS links_json
        FROM fact_graph_publications p JOIN fact_graph_builds b ON b.build_id=p.build_id
        WHERE p.scope_key=%s""",
        (scope_key if scope_key is not None else f"submission:{submission_id}",),
    ).fetchone()
    if row is None:
        return None
    graph = _decode(row["graph_metadata_json"])
    graph["internal_result"] = _decode(row["internal_result_json"])
    graph["nodes"] = [{"node_id": n["node_id"], "node_type": n["node_type"], "payload": _decode(n["payload_json"])} for n in _decode(row["nodes_json"])]
    graph["sources"] = [_decode(s["locator_json"]) for s in _decode(row["sources_json"])]
    edge_sources: dict[str, list[str]] = {}
    for source in _decode(row["edge_sources_json"]):
        edge_sources.setdefault(source["edge_id"], []).append(source["source_id"])
    graph["edges"] = [
        {**{key: e[key] for key in ("edge_id", "subject_id", "predicate", "object_id", "context_key")},
         "payload": _decode(e["payload_json"]), "source_ids": edge_sources.get(e["edge_id"], [])}
        for e in _decode(row["edges_json"])
    ]
    graph["entity_links"] = [
        {**{key: link[key] for key in ("local_id", "canonical_id", "entity_type")}, "payload": _decode(link["payload_json"])}
        for link in _decode(row["links_json"])
    ]
    return graph


def load_internal_result(conn, submission_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT b.internal_result_json FROM fact_graph_publications p
        JOIN fact_graph_builds b ON b.build_id=p.build_id WHERE p.scope_key=%s""",
        (f"submission:{submission_id}",),
    ).fetchone()
    return None if row is None else _decode(row["internal_result_json"])


def rebuild_submission_graph(conn, submission_id: int, *, pipeline_version: str | None = None,
                             policy_version: str | None = None) -> dict[str, Any]:
    """Recompile saved CPR without extraction; caller commits the new snapshot."""
    from services.fact_graph.compiler import compile_reader_graph

    internal = load_internal_result(conn, submission_id)
    if internal is None:
        raise ValueError(f"submission {submission_id} has no stored CPR")
    internal = dict(internal)
    if pipeline_version is not None:
        internal["pipeline_version"] = pipeline_version
    if policy_version is not None:
        internal["policy_version"] = policy_version
    graph = compile_reader_graph(internal, submission_id=submission_id)
    persist_fact_graph(conn, graph)
    return graph
