"""Deterministic Fact Graph examples for data-association queries."""
from __future__ import annotations

def mock_graphs() -> list[dict]:
    graphs = []
    for submission_id in (1, 2):
        document, entry, variant = f"document:{submission_id}", f"entry:{submission_id}", f"variant:{submission_id}"
        source, condition, outcome = f"source:{submission_id}", f"condition:{submission_id}", f"outcome:{submission_id}"
        locator = dict(source_id=source, source_type="paper", submission_id=submission_id,
                       document_id=document, evidence_variant_id=variant, page=3,
                       logical_field="relative_mrna_level", precision="quote", locator_status="verified",
                       quote="Relative mRNA level was 0.25.")
        record = dict(rna_type="dsRNA", target_gene="GeneA", dosage=submission_id, relative_mrna_level=0.25)
        nodes = [dict(node_id=document, node_type="document", payload={}),
                 dict(node_id=entry, node_type="entry", payload={}),
                 dict(node_id=variant, node_type="variant", payload=dict(logical_record=record, validation_status="validated")),
                 dict(node_id="gene:1", node_type="gene", payload=dict(canonical_id="1")),
                 dict(node_id="taxon:1", node_type="taxon", payload=dict(canonical_id="1")),
                 dict(node_id=condition, node_type="condition", payload=dict(fields={"rna_type": "dsRNA", "dosage": submission_id})),
                 dict(node_id=outcome, node_type="outcome", payload=dict(logical_field="relative_mrna_level", value=0.25, source_ids=[source])),
                 dict(node_id=source, node_type="source", payload=locator)]
        triples = [(document, "DOCUMENT_HAS_ENTRY", entry), (entry, "ENTRY_HAS_VARIANT", variant),
                   (variant, "VARIANT_TARGETS_GENE", "gene:1"), (variant, "VARIANT_TARGETS_PEST", "taxon:1"),
                   (variant, "VARIANT_HAS_CONDITION", condition), (variant, "VARIANT_REPORTS_OUTCOME", outcome),
                   (variant, "VARIANT_SUPPORTED_BY", source)]
        edges = [dict(edge_id=f"edge:{submission_id}:{index}", subject_id=a, predicate=p, object_id=b,
                      context_key=variant, source_ids=[source], payload={}) for index, (a, p, b) in enumerate(triples)]
        graphs.append(dict(scope_key=f"submission:{submission_id}", submission_id=submission_id,
                           origin="reader", nodes=nodes, edges=edges, sources=[locator]))
    for category in ("sigs", "higs", "migs", "vigs", "others"):
        record, source = f"record:{category}:1", f"source:record:{category}:1"
        locator = dict(source_id=source, source_type="database_row", table_name=category, row_id="1",
                       logical_field="target_gene", precision="row", locator_status="verified")
        nodes = [dict(node_id=record, node_type="record", payload=dict(category=category, logical_record={"target_gene": "GeneA", "rna_type": "dsRNA"})),
                 dict(node_id="gene:1", node_type="gene", payload=dict(canonical_id="1")),
                 dict(node_id="taxon:1", node_type="taxon", payload=dict(canonical_id="1"))]
        edges = [dict(edge_id=f"edge:{category}:{kind}", subject_id=record, predicate=predicate,
                      object_id=f"{kind}:1", context_key=record, source_ids=[source], payload={})
                 for kind, predicate in (("gene", "RECORD_HAS_GENE"), ("taxon", "RECORD_HAS_TAXON"))]
        graphs.append(dict(scope_key=record, submission_id=None, origin="database_row", nodes=nodes,
                           edges=edges, sources=[locator]))
    return graphs
