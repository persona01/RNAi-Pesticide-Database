"""Read-only Assistant adapter for B's bounded published graph query runtime.

Each returned unit keeps the typed relations the query walked, so the report
graph is rebuilt from executed facts instead of from display labels.
"""
from __future__ import annotations

from .contracts import GraphEvidenceParams, PageRowsFacts


def _immutable(*args, **kwargs):
    raise TypeError("graph evidence facts are immutable")


class FrozenDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _immutable

    def __deepcopy__(self, memo):
        return self


class FrozenList(list):
    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _immutable

    def __deepcopy__(self, memo):
        return self


def freeze_json(value):
    """Keep JSON/list compatibility with V16 projections while blocking mutation."""
    if isinstance(value, dict):
        return FrozenDict({key: freeze_json(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return FrozenList(freeze_json(item) for item in value)
    return value


def execute_public_graph(connection, params: GraphEvidenceParams, *, call_id: str, task_id: str):
    from services.data_association.graph_query import GraphQueryTool
    from services.data_association.providers import PublishedGraphProvider

    # No caller, Reader submission, workspace or run ownership can enlarge this
    # authority. This adapter never opens Shared Research State.
    provider = PublishedGraphProvider(connection, authorized_submission_ids=(), include_public_records=True)
    return GraphQueryTool(provider).execute(params.query_intent(call_id, f"assistant:{task_id}"))


def _label(*parts):
    text = [str(part).strip() for part in parts if part is not None and str(part).strip()]
    return " · ".join(text)


def node_label(node):
    """A readable name for one published graph node, never a scientific claim."""
    payload = node.get("payload") or {}
    kind = str(node.get("node_type") or "")
    node_id = node["node_id"]
    if kind == "database_record":
        return _label(payload.get("category"), payload.get("row_id")) or node_id
    if kind in {"gene", "taxon"}:
        return _label(kind, payload.get("namespace"), payload.get("canonical_id")) or node_id
    if kind in {"unresolved_gene", "unresolved_taxon"}:
        return _label("unresolved", kind.split("_", 1)[0], payload.get("label")) or node_id
    if kind == "rna_sequence":
        sequence = str(payload.get("normalized_sequence") or "")
        return _label("sequence", f"{sequence[:12]}…" if len(sequence) > 12 else sequence) or "sequence"
    if kind == "outcome":
        value = payload.get("value")
        return _label("outcome", payload.get("logical_field"),
                      value if isinstance(value, (str, int, float)) else None,
                      payload.get("unit")) or "outcome"
    if kind == "condition":
        fields = payload.get("fields")
        if isinstance(fields, dict) and fields:
            key = sorted(fields)[0]
            value = fields[key]
            return _label("condition", key, value if isinstance(value, (str, int, float)) else None) or "condition"
        return _label("condition", payload.get("arm"), payload.get("experiment")) or "condition"
    if kind == "paper_entry":
        return _label("entry", payload.get("entry_id")) or node_id
    if kind == "evidence_variant":
        return _label("variant", payload.get("entry_id"), payload.get("evidence_variant_id")) or node_id
    if kind == "document":
        publication = payload.get("publication") if isinstance(payload.get("publication"), dict) else {}
        return _label(publication.get("title"), payload.get("document_id")) or "document"
    return node_id


def _unit_relations(unit, nodes, edges):
    """The typed facts this query walked, named by the node at each end.

    A provenance ``source`` node stays with ``source_locators``. It is not a
    research object, so it never becomes an endpoint of the report graph.
    """
    relations = []
    for edge_id in unit.graph_edge_ids:
        edge = edges.get(edge_id)
        if edge is None or edge.get("predicate") == "VARIANT_SUPPORTED_BY":
            continue
        predicate = str(edge.get("predicate") or "")
        source, target = nodes.get(edge.get("subject_id")), nodes.get(edge.get("object_id"))
        if not predicate or source is None or target is None:
            continue
        if "source" in {source.get("node_type"), target.get("node_type")}:
            continue
        relations.append({
            "source": {"object_type": source["node_type"], "object_id": source["node_id"]},
            "target": {"object_type": target["node_type"], "object_id": target["node_id"]},
            "relation": predicate,
            "claim_type": "reported_result",
            "source_label": node_label(source),
            "target_label": node_label(target),
        })
    return relations


def expansion_facts(expansion):
    """Preserve expansion provenance and expose ordinary citable row facts."""
    nodes = {node["node_id"]: node for node in expansion.subgraph.nodes}
    edges = {edge["edge_id"]: edge for edge in expansion.subgraph.edges}
    rows = []
    for unit in expansion.evidence_units:
        row = dict(unit.logical_record)
        row.update({
            "evidence_unit_id": unit.evidence_unit_id,
            "subject_ref": unit.subject_ref.model_dump(mode="json"),
            "source_locators": list(unit.source_locators),
            "source_details": [dict(value) for value in unit.source_details],
            "condition_contexts": [dict(value) for value in unit.condition_contexts],
            "outcome_atoms": [atom.model_dump(mode="json") for atom in unit.outcome_atoms],
            "validation_status": unit.validation_status,
            "review_flags": list(unit.review_flags),
            "matched_path_template": unit.matched_path_template,
            "relations": _unit_relations(unit, nodes, edges),
        })
        rows.append(row)
    page = PageRowsFacts(
        rows=rows, row_count=expansion.returned_count,
        returned_count=expansion.returned_count, total_count=expansion.total_count,
        limit=expansion.limit, offset=expansion.offset, has_more=expansion.has_more,
        is_truncated=expansion.offset > 0 or expansion.has_more,
    )
    return {**page.model_dump(mode="json"), "expansion": expansion.model_dump(mode="json"),
            "count_unit": "evidence_unit", "warnings": list(expansion.warnings)}
