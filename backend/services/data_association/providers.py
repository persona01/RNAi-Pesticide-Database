"""Read-only adapters. Authorization is bound by trusted callers at construction."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Iterable, Protocol
from services.fact_graph.schema import TYPE_ALIASES


SOURCE_FIELDS = frozenset({"source_id", "source_type", "document_id", "submission_id", "table_name", "row_id",
                           "evidence_variant_id", "logical_field", "page", "section", "figure_or_table", "quote",
                           "char_start", "char_end", "precision", "locator_status"})
NODE_FIELDS = frozenset({"document_id", "publication", "author_claims", "identity_status", "entry_id", "evidence_variant_id",
                         "category", "logical_record", "validation_status", "review_flags", "label", "namespace",
                         "canonical_id", "taxon_scope", "resolution_status", "normalized_sequence", "normalization",
                         "fields", "experiment_id", "arm_id", "experiment", "arm", "control_arm", "measurement_id", "logical_field",
                         "field", "value", "raw_value", "unit", "timepoint", "source_ids", "submission_id"})


def _visible_node(node):
    allowed = SOURCE_FIELDS if node["node_type"] == "source" else NODE_FIELDS
    return dict(node, payload={key: deepcopy(value) for key, value in node.get("payload", {}).items() if key in allowed})


@dataclass(frozen=True)
class GraphSnapshot:
    nodes: dict[str, dict[str, Any]]
    edges: tuple[dict[str, Any], ...]
    sources: dict[str, dict[str, Any]]
    node_snapshots: tuple[dict[str, Any], ...] = ()
    edge_snapshots: tuple[dict[str, Any], ...] = ()


class GraphProvider(Protocol):
    def load(self) -> GraphSnapshot: ...


def _snapshot(graphs: Iterable[dict]) -> GraphSnapshot:
    nodes, edges, sources = {}, {}, {}
    node_snapshots, edge_snapshots = [], []
    for graph in graphs:
        submission_id = graph.get("submission_id")
        public_record = graph.get("origin") == "database_row"
        build_id = str(graph.get("build_id") or "")
        for source in graph.get("sources", ()):
            if public_record:
                valid = (source.get("source_type") == "database_row" and
                         graph.get("scope_key") == f"record:{source.get('table_name')}:{source.get('row_id')}")
            else:
                valid = source.get("source_type") == "paper" and source.get("submission_id") == submission_id
            if valid:
                sources[source["source_id"]] = {key: deepcopy(value) for key, value in source.items() if key in SOURCE_FIELDS}
        for node in graph.get("nodes", ()):
            if node["node_type"] == "source":
                # Never use a source node payload to bypass locator ownership checks.
                continue
            snapshot = dict(node_id=node["node_id"],
                             node_type=TYPE_ALIASES.get(node["node_type"], node["node_type"]),
                             payload=deepcopy(node.get("payload") or {}))
            nodes.setdefault(node["node_id"], snapshot)
            node_snapshots.append(dict(_visible_node(snapshot), build_id=build_id))
        for source in graph.get("sources", ()):
            if source["source_id"] in sources:
                node_snapshots.append(dict(node_id=source["source_id"], node_type="source",
                                           payload=deepcopy(sources[source["source_id"]]), build_id=build_id))
        for edge in graph.get("edges", ()):
            edges[edge["edge_id"]] = deepcopy(edge)
            edge_snapshots.append(dict(
                edge_id=edge["edge_id"], subject_id=edge["subject_id"], object_id=edge["object_id"],
                predicate=edge["predicate"], context_key=edge.get("context_key", ""),
                source_ids=deepcopy(edge.get("source_ids") or []),
                payload={key: deepcopy(value) for key, value in (edge.get("payload") or {}).items()
                         if key in {"validation_status", "review_flags"}}, build_id=build_id))
    for source_id, source in sources.items():
        nodes[source_id] = dict(node_id=source_id, node_type="source", payload=source)
    # A source missing from the authorized locator set must not leak as a node.
    return GraphSnapshot(nodes=nodes, edges=tuple(edges[key] for key in sorted(edges)), sources=sources,
                         node_snapshots=tuple(node_snapshots), edge_snapshots=tuple(edge_snapshots))


class MockGraphProvider:
    def __init__(self, graphs: Iterable[dict] | None = None, *, authorized_submission_ids: Iterable[int] = (1, 2),
                 include_public_records: bool = True, scenario: str = "normal"):
        if graphs is None:
            from .fixtures import mock_graphs
            graphs = mock_graphs()
        self._graphs = deepcopy(tuple(graphs))
        self._authorized = frozenset(authorized_submission_ids)
        self._include_public = include_public_records
        self._scenario = scenario
        self.load_count = 0

    def load(self) -> GraphSnapshot:
        self.load_count += 1
        if self._scenario == "failed":
            raise RuntimeError("mock provider unavailable")
        if self._scenario == "owner_mismatch":
            return _snapshot(())
        graphs = [deepcopy(graph) for graph in self._graphs
                  if (graph.get("origin") == "reader" and graph.get("submission_id") in self._authorized)
                  or (graph.get("origin") == "database_row" and self._include_public
                      and graph.get("submission_id") is None)]
        if self._scenario == "source_missing":
            for graph in graphs:
                graph["sources"] = []
        if self._scenario == "empty":
            for graph in graphs:
                graph["edges"] = []
        return _snapshot(graphs)


class PublishedGraphProvider:
    """Reads only publication pointers; draft builds are never query candidates.

    ``authorized_submission_ids`` must come from server-side ownership checks,
    never from the research intent. Public database rows have separate provenance.
    No write/SQL-execution capability is exposed through GraphQueryTool.
    """
    def __init__(self, connection, *, authorized_submission_ids: Iterable[int], include_public_records: bool = True):
        self._connection = connection
        self._authorized = frozenset(int(value) for value in authorized_submission_ids)
        self._include_public = bool(include_public_records)

    def load(self) -> GraphSnapshot:
        from backend_operator.fact_graph_repository import load_published_graph

        rows = self._connection.execute(
            """SELECT p.scope_key, b.submission_id, b.graph_metadata_json->>'origin' AS origin
               FROM fact_graph_publications p
               JOIN fact_graph_builds b ON b.build_id = p.build_id
               WHERE (b.graph_metadata_json->>'origin' = 'reader' AND b.submission_id = ANY(%s))
                  OR (b.graph_metadata_json->>'origin' = 'database_row' AND %s)
               ORDER BY p.scope_key""",
            (sorted(self._authorized), self._include_public),
        ).fetchall()
        graphs = []
        for row in rows:
            # Recheck the loaded publication, including its source scope, rather
            # than trusting list-time metadata across READ COMMITTED statements.
            graph = load_published_graph(self._connection, scope_key=row["scope_key"])
            if graph is None or graph.get("scope_key") != row["scope_key"]:
                continue
            if graph.get("origin") == "reader" and graph.get("submission_id") in self._authorized:
                graphs.append(graph)
            elif graph.get("origin") == "database_row" and self._include_public and graph.get("submission_id") is None:
                graphs.append(graph)
        return _snapshot(graphs)
