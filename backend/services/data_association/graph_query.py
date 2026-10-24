"""Execute only the five registered paths over an authorized published snapshot."""
from __future__ import annotations

import hashlib
import math
from copy import deepcopy
from typing import Any

from pydantic import ValidationError

from .contracts import (EvidenceExpansionResult, EvidenceQueryIntent, EvidenceUnit, EvidenceWorkspace,
                        ObjectRef, OutcomeAtom, Subgraph)
from .planner import FixedQueryPlanner, UnsupportedQuery, canonical_json, logical_fields, semantic_dedup_key
from .providers import GraphProvider, GraphSnapshot


def _union_path(left, right):
    return (left[0] | right[0], left[1] | right[1])


class _Traversal:
    def __init__(self, graph: GraphSnapshot):
        self.graph = graph
        self.outgoing, self.incoming = {}, {}
        for edge in graph.edges:
            self.outgoing.setdefault(edge["subject_id"], []).append(edge)
            self.incoming.setdefault(edge["object_id"], []).append(edge)

    def hop(self, starts, predicate, *, reverse=False):
        found = {}
        for node_id, path in starts.items():
            for edge in (self.incoming if reverse else self.outgoing).get(node_id, ()):
                target = edge["subject_id"] if reverse else edge["object_id"]
                if edge["predicate"] != predicate or target not in self.graph.nodes:
                    continue
                candidate = (path[0] | {target}, path[1] | {edge["edge_id"]})
                found[target] = _union_path(found.get(target, (set(), set())), candidate)
        return found

    def variants(self, anchor):
        seed = {anchor.object_id: ({anchor.object_id}, set())}
        if anchor.object_type == "evidence_variant":
            return seed
        if anchor.object_type == "paper_entry":
            return self.hop(seed, "ENTRY_HAS_VARIANT")
        if anchor.object_type == "document":
            return self.hop(self.hop(seed, "DOCUMENT_HAS_ENTRY"), "ENTRY_HAS_VARIANT")
        if anchor.object_type == "database_record":
            return self.hop(seed, "DB_RECORD_PROJECTS_VARIANT")
        if anchor.object_type == "outcome":
            return self.hop(seed, "VARIANT_REPORTS_OUTCOME", reverse=True)
        return {}

    def execute_anchor(self, anchor, intent):
        seed = {anchor.object_id: ({anchor.object_id}, set())}
        template = intent.path_template_id
        if template == "entry_to_variants_v1":
            return self.variants(anchor)
        if template == "gene_to_variants_v1":
            if anchor.object_type == "gene":
                genes = seed
            elif anchor.object_type == "database_record":
                genes = self.hop(seed, "RECORD_HAS_GENE")
            else:
                genes = self.hop(self.variants(anchor), "VARIANT_TARGETS_GENE")
            return self.hop(genes, "VARIANT_TARGETS_GENE", reverse=True)
        if template == "variant_to_context_v1":
            predicate = "VARIANT_HAS_CONDITION" if intent.target_type == "condition" else "VARIANT_REPORTS_OUTCOME"
            return self.hop(self.variants(anchor), predicate)
        if template == "variant_to_sources_v1":
            variants = self.variants(anchor)
            found = self.hop(variants, "VARIANT_SUPPORTED_BY")
            if anchor.object_type == "outcome":
                payload = self.graph.nodes[anchor.object_id]["payload"]
                bound = set(payload.get("source_ids") or ())
                for edge in self.incoming.get(anchor.object_id, ()):
                    if edge["predicate"] == "VARIANT_REPORTS_OUTCOME":
                        bound.update(edge.get("source_ids") or ())
                found = {key: path for key, path in found.items() if key in bound}
            return found
        if template == "variant_to_records_v1":
            if anchor.object_type == "taxon":
                return self.hop(seed, "RECORD_HAS_TAXON", reverse=True)
            genes = seed if anchor.object_type == "gene" else self.hop(seed, "VARIANT_TARGETS_GENE")
            found = self.hop(genes, "RECORD_HAS_GENE", reverse=True)
            if anchor.object_type == "evidence_variant":
                for key, path in self.hop(seed, "DB_RECORD_PROJECTS_VARIANT", reverse=True).items():
                    found[key] = _union_path(found.get(key, (set(), set())), path)
            return found
        raise UnsupportedQuery("unregistered traversal")


def _matches_scope(record, scopes):
    for scope in scopes:
        actual = record.get(scope.field_concept)
        if actual is None:
            return False  # Missing facts cannot prove inequality either.
        expected = scope.value
        if scope.operator in {"gt", "gte", "lt", "lte"}:
            try:
                a, b = float(actual), float(expected)
            except (ValueError, TypeError):
                return False
            if not math.isfinite(a) or not math.isfinite(b):
                return False
            matched = {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[scope.operator]
        else:
            def normalized(value):
                return value.casefold().strip() if isinstance(value, str) and scope.value_match_mode == "canonical" else value
            a = normalized(actual)
            if scope.operator == "in":
                matched = a in [normalized(value) for value in expected]
            else:
                same = a == normalized(expected)
                matched = same if scope.operator == "eq" else not same
        if not matched:
            return False
    return True


class GraphQueryTool:
    def __init__(self, provider: GraphProvider, planner: FixedQueryPlanner | None = None):
        self._provider = provider
        self._planner = planner or FixedQueryPlanner()

    @property
    def provider(self) -> GraphProvider:
        return self._provider

    def accessible_refs(self, refs: tuple[ObjectRef, ...]) -> tuple[ObjectRef, ...]:
        """Resolve existing identities in the same authorized view as queries.

        This performs no traversal and creates no facts or Evidence Units.
        Query execution rechecks visibility when the reference is later used.
        """
        if not refs:
            return ()
        graph = self._provider.load()
        return tuple(ref for ref in refs
                     if graph.nodes.get(ref.object_id, {}).get("node_type") == ref.object_type)

    def execute(self, intent: EvidenceQueryIntent | dict, *, workspace: EvidenceWorkspace | dict | None = None) -> EvidenceExpansionResult:
        raw_id = intent.intent_id if isinstance(intent, EvidenceQueryIntent) else str(intent.get("intent_id", "")) if isinstance(intent, dict) else ""
        try:
            parsed = self._planner.plan(intent, workspace=workspace)
        except (ValidationError, UnsupportedQuery, ValueError, TypeError):
            # Validation errors may include arbitrary caller text; emit a stable
            # message and never embed SQL or credentials from rejected input.
            return EvidenceExpansionResult(query_id="", intent_id=raw_id, status="unsupported_query",
                                           error={"code": "unsupported_query", "message": "Query does not satisfy the registered template contract."})
        identity = dict(run_id=parsed.run_id, intent_id=parsed.intent_id, semantic_key=semantic_dedup_key(parsed))
        query_id = "q:" + hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest()
        try:
            graph = self._provider.load()
            for anchor in parsed.anchor_refs:
                node = graph.nodes.get(anchor.object_id)
                if node is None or node["node_type"] != anchor.object_type:
                    return EvidenceExpansionResult(query_id=query_id, intent_id=parsed.intent_id, status="failed",
                                                   error={"code": "anchor_not_accessible", "message": "An anchor is unavailable in the authorized published graph."})
            return self._execute(graph, parsed, query_id)
        except Exception:
            return EvidenceExpansionResult(query_id=query_id, intent_id=parsed.intent_id, status="failed",
                                           error={"code": "provider_failed", "message": "The published graph could not be queried."})

    def _execute(self, graph, intent, query_id):
        traversal = _Traversal(graph)
        candidate_sets = [traversal.execute_anchor(anchor, intent) for anchor in intent.anchor_refs]
        subjects = set(candidate_sets[0])
        for candidates in candidate_sets[1:]:
            subjects = subjects & set(candidates) if intent.anchor_operator == "all" else subjects | set(candidates)
        units = []
        for subject in sorted(subjects):
            if graph.nodes[subject]["node_type"] != intent.target_type:
                continue
            path = (set(), set())
            for candidates in candidate_sets:
                path = _union_path(path, candidates.get(subject, (set(), set())))
            unit = self._unit(graph, traversal, intent, query_id, subject, path)
            if _matches_scope(unit.logical_record, intent.scope):
                units.append(unit)
        total = len(units)
        page = units[intent.offset:intent.offset + intent.limit]
        has_more = intent.offset + len(page) < total
        warnings = sorted({flag for unit in page for flag in unit.review_flags if flag == "source_missing"})
        if intent.path_template_id == "variant_to_sources_v1" and not page:
            anchor_variants = {node for anchor in intent.anchor_refs for node in traversal.variants(anchor)}
            if any(edge["predicate"] == "VARIANT_SUPPORTED_BY" and edge["object_id"] not in graph.sources
                   for variant in anchor_variants for edge in traversal.outgoing.get(variant, ())):
                warnings.append("source_missing")
        node_ids = {node for unit in page for node in unit.graph_node_ids} | {ref.object_id for ref in intent.anchor_refs}
        edge_ids = {edge for unit in page for edge in unit.graph_edge_ids}
        snapshot_nodes = tuple(dict(deepcopy(node), build_id=node.get("build_id", "")) for node in (graph.node_snapshots or tuple(graph.nodes.values()))
                               if node["node_id"] in node_ids)
        snapshot_edges = tuple(dict(deepcopy(edge), build_id=edge.get("build_id", ""), source_ids=sorted(set(edge.get("source_ids") or ()) & graph.sources.keys()))
                               for edge in (graph.edge_snapshots or graph.edges)
                               if edge["edge_id"] in edge_ids and edge["subject_id"] in node_ids and edge["object_id"] in node_ids)
        return EvidenceExpansionResult(
            query_id=query_id, intent_id=intent.intent_id, status="ok" if page else "empty",
            returned_count=len(page), total_count=total, offset=intent.offset, limit=intent.limit,
            truncated=len(page) < total, has_more=has_more,
            page_status="ok" if page else "page_out_of_range" if total and intent.offset >= total else "empty",
            evidence_units=tuple(page), warnings=tuple(sorted(set(warnings))),
            subgraph=Subgraph(nodes=snapshot_nodes, edges=snapshot_edges))

    @staticmethod
    def _unit(graph, traversal, intent, query_id, subject, path):
        node = graph.nodes[subject]
        node_ids, edge_ids = set(path[0]), set(path[1])
        # Matching paths explain retrieval; they do not establish ownership of
        # the subject's conditions or outcomes. Only a direct ownership edge can.
        kind = node["node_type"]
        if kind == "evidence_variant":
            variants = {subject}
        elif kind == "database_record":
            variants = set(traversal.hop({subject: ({subject}, set())}, "DB_RECORD_PROJECTS_VARIANT"))
        else:
            predicate = {"source": "VARIANT_SUPPORTED_BY", "condition": "VARIANT_HAS_CONDITION",
                         "outcome": "VARIANT_REPORTS_OUTCOME"}.get(kind)
            variants = {edge["subject_id"] for edge in traversal.incoming.get(subject, ())
                        if edge["predicate"] == predicate and edge["subject_id"] in graph.nodes
                        and graph.nodes[edge["subject_id"]]["node_type"] == "evidence_variant"}
        # A shared source does not imply that any one variant owns all its facts.
        variant = next(iter(variants)) if len(variants) == 1 else None
        payload = graph.nodes[variant]["payload"] if variant else node["payload"]
        record_payload = node["payload"] if node["node_type"] == "database_record" else payload
        record = {key: value for key, value in record_payload.get("logical_record", {}).items() if key in logical_fields()}
        conditions, atoms, sources, flags = [], [], set(), set(payload.get("review_flags") or ())
        if variant:
            node_ids.add(variant)
            if kind == "database_record":
                edge_ids.update(edge["edge_id"] for edge in traversal.outgoing.get(subject, ())
                                if edge["predicate"] == "DB_RECORD_PROJECTS_VARIANT" and edge["object_id"] == variant)
            for edge in traversal.outgoing.get(variant, ()):
                target = graph.nodes.get(edge["object_id"])
                sources.update(edge.get("source_ids") or ())
                if target is None:
                    if edge["predicate"] == "VARIANT_SUPPORTED_BY":
                        flags.add("source_missing")
                    continue
                node_ids.add(target["node_id"])
                edge_ids.add(edge["edge_id"])
                target_payload = target["payload"]
                if edge["predicate"] == "VARIANT_HAS_CONDITION":
                    context = {key: deepcopy(target_payload[key]) for key in ("experiment_id", "arm_id", "experiment", "arm", "control_arm") if key in target_payload}
                    conditions.append(dict(condition_ref=target["node_id"], fields={key: value for key, value in target_payload.get("fields", {}).items() if key in logical_fields()}, **context))
                elif edge["predicate"] == "VARIANT_REPORTS_OUTCOME":
                    bound_sources = set(target_payload.get("source_ids") or ()) | set(edge.get("source_ids") or ())
                    sources.update(bound_sources)
                    atoms.append(OutcomeAtom(field=str(target_payload.get("logical_field") or target_payload.get("field") or ""),
                                             raw_value=target_payload.get("value", target_payload.get("raw_value")),
                                             unit=target_payload.get("unit"), timepoint=target_payload.get("timepoint"),
                                             measurement_id=target_payload.get("measurement_id"),
                                             arm_id=target_payload.get("arm_id"), experiment_id=target_payload.get("experiment_id"),
                                             outcome_ref=target["node_id"], source_locators=tuple(sorted(bound_sources & graph.sources.keys()))))
                elif edge["predicate"] == "VARIANT_SUPPORTED_BY":
                    sources.add(target["node_id"])
        if node["node_type"] == "database_record":
            for edge in traversal.outgoing.get(subject, ()):
                sources.update(edge.get("source_ids") or ())
            # Database rows with only fields still have row-level source locators.
            sources.update(key for key, source in graph.sources.items()
                           if source.get("source_type") == "database_row" and subject == f"record:{source.get('table_name')}:{source.get('row_id')}")
        if kind == "source":
            sources.add(subject)
        # The path can pass through other papers. Its edges explain retrieval,
        # but their locators are not provenance for the target's own facts.
        if sources - graph.sources.keys() or not sources:
            flags.add("source_missing")
        sources &= graph.sources.keys()
        node_ids.update(sources)
        # Paper metadata/author statements retain their own source nodes; these
        # are graph context, not provenance reassigned to the treatment outcome.
        for node_id in tuple(node_ids):
            paper = graph.nodes.get(node_id, {})
            if paper.get("node_type") == "document":
                paper_payload = paper.get("payload") or {}
                for item in [paper_payload.get("publication") or {}, *paper_payload.get("author_claims", [])]:
                    node_ids.update(set(item.get("source_ids") or []) & graph.sources.keys())
        status = payload.get("validation_status", "needs_review")
        if status not in {"validated", "needs_review", "unresolved"}:
            status = "needs_review"
        if flags and status == "validated":
            status = "needs_review"
        identity = dict(query_id=query_id, subject=subject)
        return EvidenceUnit(
            evidence_unit_id="eu:" + hashlib.sha256(canonical_json(identity).encode("utf-8")).hexdigest(),
            query_id=query_id, anchor_refs=intent.anchor_refs,
            subject_ref=ObjectRef(object_type=node["node_type"], object_id=subject), variant_ref=variant,
            condition_refs=tuple(sorted(item["condition_ref"] for item in conditions)),
            condition_contexts=tuple(conditions), outcome_atoms=tuple(atoms), source_locators=tuple(sorted(sources)),
            source_details=tuple(graph.sources[key] for key in sorted(sources)), logical_record=record,
            matched_path_template=intent.path_template_id,
            why_matched=f"Published facts match {intent.path_template_id} with {intent.anchor_operator} anchor semantics and {len(intent.scope)} scope filters.",
            graph_node_ids=tuple(sorted(node_ids)), graph_edge_ids=tuple(sorted(edge_ids)),
            validation_status=status, review_flags=tuple(sorted(flags)))
