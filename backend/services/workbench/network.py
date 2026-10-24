"""Deterministic graph projection. Only explicit accepted relations become edges."""
from __future__ import annotations

import hashlib
import json

from .contracts import (
    EvidenceIndexEntry, InputSnapshot, NetworkEdge, NetworkNode, ObjectRef,
    PositiveReference, ReportNetwork,
)


def node_id(ref: ObjectRef) -> str:
    return f"node:{ref.object_type}:{ref.object_id}"


def referenced_evidence_closure(index: dict[str, EvidenceIndexEntry], used: set[str]) -> dict[str, EvidenceIndexEntry]:
    """Retain accepted endpoint sources needed to interpret cited relations."""
    by_subject: dict[str, list[str]] = {}
    for uid, entry in index.items():
        if entry.subject_ref:
            by_subject.setdefault(node_id(entry.subject_ref), []).append(uid)
    retained = set(used)
    queue = list(used)
    while queue:
        entry = index[queue.pop()]
        for relation in entry.relations:
            for endpoint in (relation.source, relation.target):
                for uid in by_subject.get(node_id(endpoint), ()):
                    if uid not in retained:
                        retained.add(uid)
                        queue.append(uid)
    return {uid: entry for uid, entry in index.items() if uid in retained}


def project_network(
    snapshot: InputSnapshot,
    evidence_index: dict[str, EvidenceIndexEntry],
    cases: tuple[PositiveReference, ...] = (),
    *, max_nodes: int = 120, max_edges: int = 240,
) -> ReportNetwork:
    if max_nodes < 1 or max_edges < 1:
        raise ValueError("graph bounds must be positive")
    nodes: dict[str, NetworkNode] = {}
    selected = {m.id: m for m in snapshot.materials}
    case_by_unit = {uid: c for c in cases for uid in c.evidence_unit_ids}

    def add(ref, *, kind, label, uid=None):
        key = node_id(ref)
        previous = nodes.get(key)
        units = tuple(dict.fromkeys((*previous.evidence_unit_ids, uid))) if previous and uid else (
            previous.evidence_unit_ids if previous else (uid,) if uid else ()
        )
        nodes[key] = NetworkNode(id=key, kind=kind, label=label,
                                 is_anchor=kind == "input", object_ref=ref,
                                 evidence_unit_ids=units)

    # Input nodes are saved material anchors, not newly inferred scientific facts.
    for material in snapshot.materials:
        add(ObjectRef(object_type="material", object_id=material.id), kind="input",
            label=material.title or material.id)
    for uid, entry in evidence_index.items():
        for mid in entry.material_ids:
            if mid not in selected:
                raise ValueError("network references unselected material")
            add(ObjectRef(object_type="material", object_id=mid), kind="input",
                label=selected[mid].title or mid, uid=uid)
        if entry.subject_ref:
            ref = entry.subject_ref
            if ref.object_type == "material":
                if ref.object_id not in selected:
                    raise ValueError("subject references unselected material")
                add(ref, kind="input", label=selected[ref.object_id].title or ref.object_id, uid=uid)
            else:
                case = case_by_unit.get(uid)
                add(ref, kind="positive_case" if case else "object",
                    label=case.title if case else ref.object_id, uid=uid)

    edges: dict[str, NetworkEdge] = {}
    for uid, entry in evidence_index.items():
        for relation in entry.relations:
            source, target = node_id(relation.source), node_id(relation.target)
            if source not in nodes or target not in nodes:
                continue
            if relation.claim_type == "computed_relation" and entry.source_kind != "computation":
                continue
            if relation.claim_type == "reported_result" and entry.source_kind not in {"database", "reader"}:
                continue
            identity = json.dumps([uid, relation.model_dump(mode="json")], sort_keys=True, ensure_ascii=False)
            eid = "edge:" + hashlib.sha256(identity.encode()).hexdigest()[:24]
            edges[eid] = NetworkEdge(id=eid, source=source, target=target,
                                    relation=relation.relation, claim_type=relation.claim_type,
                                    evidence_unit_ids=(uid,), source_kind=entry.source_kind,
                                    parameters=entry.parameters)
    # Prioritize anchors and their immediate neighborhood, then bound display.
    anchors = {n.id for n in nodes.values() if n.is_anchor}
    neighbors = {endpoint for e in edges.values() if e.source in anchors or e.target in anchors
                 for endpoint in (e.source, e.target)}
    ordered = sorted(nodes.values(), key=lambda n: (0 if n.id in anchors else 1 if n.id in neighbors else 2, n.id))
    shown_nodes = tuple(ordered[:max_nodes])
    shown_ids = {n.id for n in shown_nodes}
    shown_edges = tuple(e for e in edges.values() if e.source in shown_ids and e.target in shown_ids)[:max_edges]
    return ReportNetwork(nodes=shown_nodes, edges=shown_edges,
                         total_nodes=len(nodes), total_edges=len(edges),
                         truncated=len(shown_nodes) < len(nodes) or len(shown_edges) < len(edges))
