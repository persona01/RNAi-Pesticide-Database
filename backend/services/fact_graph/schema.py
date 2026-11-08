"""Versioned node names and fixed predicates shared by graph producers."""
from __future__ import annotations

import hashlib
import json

GRAPH_SCHEMA_VERSION = "fact-graph-2"
TYPE_ALIASES = {"entry": "paper_entry", "variant": "evidence_variant",
                "record": "database_record", "rna": "rna_sequence"}
PREDICATES = frozenset({
    "DOCUMENT_HAS_ENTRY", "ENTRY_HAS_VARIANT", "VARIANT_TARGETS_GENE",
    "VARIANT_TARGETS_PEST", "VARIANT_USES_SEQUENCE", "VARIANT_HAS_CONDITION",
    "VARIANT_REPORTS_OUTCOME", "VARIANT_SUPPORTED_BY", "DB_RECORD_PROJECTS_VARIANT",
    "RECORD_HAS_GENE", "RECORD_HAS_TAXON",
})
NODE_TYPES = frozenset({
    "document", "paper_entry", "evidence_variant", "database_record", "taxon", "gene", "rna_sequence",
    "unresolved_taxon", "unresolved_gene", "condition", "outcome", "source",
})


def stable_id(prefix, payload):
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return prefix + ":" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def variant_node_id(submission_id, evidence_variant_id):
    """The one graph identity of a Reader evidence variant."""
    return f"variant:{submission_id}:{evidence_variant_id}"


def build_identity(scope_key, pipeline_version, policy_version):
    return stable_id("build", dict(scope_key=scope_key, pipeline_version=pipeline_version,
                                   policy_version=policy_version, graph_schema_version=GRAPH_SCHEMA_VERSION))


def validate_graph(graph):
    """Reject malformed, unsupported or dangling facts before the first write."""
    if graph.get("graph_schema_version") != GRAPH_SCHEMA_VERSION:
        raise ValueError("Unsupported graph schema")
    if graph.get("origin") not in {"reader", "database_row"}:
        raise ValueError("Only Reader and database rows may publish facts")
    if graph["origin"] == "reader" and graph.get("scope_key") != f"submission:{graph.get('submission_id')}":
        raise ValueError("Reader graph scope mismatch")
    if graph["origin"] == "database_row" and (graph.get("submission_id") is not None or not graph.get("scope_key", "").startswith("record:")):
        raise ValueError("Database graph scope mismatch")
    if graph.get("build_id") != build_identity(graph["scope_key"], graph["pipeline_version"], graph["policy_version"]):
        raise ValueError("Invalid graph build identity")
    indexes = {}
    for collection, key in (("nodes", "node_id"), ("edges", "edge_id"), ("sources", "source_id")):
        values = graph.get(collection) or []
        indexes[collection] = {item[key]: item for item in values}
        if len(indexes[collection]) != len(values) or any(not item[key] for item in values):
            raise ValueError(f"Duplicate or missing {key}")
    nodes, sources = indexes["nodes"], indexes["sources"]
    for source in sources.values():
        if source.get("precision") not in {"row", "page", "section", "figure", "quote", "char_span", "unresolved"}:
            raise ValueError("Invalid source precision")
        if source.get("locator_status") not in {"verified", "unverified", "missing"}:
            raise ValueError("Invalid source locator status")
        expected_type = "paper" if graph["origin"] == "reader" else "database_row"
        if source.get("source_type") != expected_type:
            raise ValueError("Unsupported fact source origin")
        if nodes.get(source["source_id"], {}).get("payload") != source:
            raise ValueError("Source node and locator disagree")
    for node in nodes.values():
        if node["node_type"] not in NODE_TYPES:
            raise ValueError("Unsupported graph node type")
    signatures = set()
    for edge in graph.get("edges", []):
        signature = tuple(edge[key] for key in ("subject_id", "predicate", "object_id", "context_key"))
        if edge["predicate"] not in PREDICATES or signature in signatures:
            raise ValueError("Unsupported or duplicate graph edge")
        if edge["edge_id"] != stable_id("edge", dict(zip(("subject_id", "predicate", "object_id", "context_key"), signature))):
            raise ValueError("Invalid edge identity")
        signatures.add(signature)
        if edge["subject_id"] not in nodes or edge["object_id"] not in nodes:
            raise ValueError("Dangling graph edge")
        if not set(edge.get("source_ids") or []).issubset(sources):
            raise ValueError("Dangling edge source")
    for link in graph.get("entity_links", []):
        if link["local_id"] not in nodes or link["canonical_id"] not in nodes:
            raise ValueError("Dangling canonical link")
        if nodes[link["canonical_id"]]["node_type"] not in {"gene", "taxon", "rna_sequence"}:
            raise ValueError("Unresolved entity cannot be canonical")
        if not set((link.get("payload") or {}).get("source_ids") or []).issubset(sources):
            raise ValueError("Dangling canonical link source")
    return graph


class GraphBuilder:
    def __init__(self, *, scope_key, submission_id, pipeline_version, policy_version, origin):
        self.graph = dict(graph_schema_version=GRAPH_SCHEMA_VERSION, scope_key=scope_key,
                          submission_id=submission_id, pipeline_version=pipeline_version,
                          policy_version=policy_version, origin=origin,
                          build_id=build_identity(scope_key, pipeline_version, policy_version))
        self.nodes, self.edges, self.sources, self.links = {}, {}, {}, {}

    def node(self, node_id, node_type, payload):
        node = dict(node_id=node_id, node_type=TYPE_ALIASES.get(node_type, node_type), payload=payload)
        if node_id in self.nodes and self.nodes[node_id] != node:
            raise ValueError(f"Conflicting node payload: {node_id}")
        self.nodes[node_id] = node
        return node_id

    def source(self, source):
        source_id = source["source_id"]
        if source_id in self.sources and self.sources[source_id] != source:
            raise ValueError(f"Conflicting source: {source_id}")
        self.sources[source_id] = source
        self.node(source_id, "source", source)
        return source_id

    def edge(self, subject_id, predicate, object_id, *, context_key, source_ids=(), payload=None):
        identity = dict(subject_id=subject_id, predicate=predicate, object_id=object_id, context_key=context_key)
        edge_id = stable_id("edge", identity)
        edge = self.edges.setdefault(edge_id, dict(edge_id=edge_id, **identity, payload=payload or {}, source_ids=[]))
        edge["source_ids"] = sorted(set(edge["source_ids"]) | set(source_ids))
        return edge_id

    def link(self, local_id, canonical_id, entity_type, **payload):
        entity_type = TYPE_ALIASES.get(entity_type, entity_type)
        self.links[(local_id, canonical_id, entity_type)] = dict(
            local_id=local_id, canonical_id=canonical_id, entity_type=entity_type, payload=payload)

    def finish(self, **extra):
        graph = dict(self.graph, nodes=[self.nodes[k] for k in sorted(self.nodes)],
                     edges=[self.edges[k] for k in sorted(self.edges)],
                     sources=[self.sources[k] for k in sorted(self.sources)],
                     entity_links=[self.links[k] for k in sorted(self.links)], **extra)
        return validate_graph(graph)
