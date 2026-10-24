"""Map existing business rows to facts; this module never writes those rows."""
from __future__ import annotations

from services.ai_reader_pipeline.contract import _gene_parts
from .entities import CanonicalResolver, canonical_sequence
from .fields import logical_record
from .schema import GraphBuilder, stable_id

CATEGORIES = frozenset({"sigs", "higs", "migs", "vigs", "others"})


def map_database_row(category, row, *, row_id=None, resolver=None):
    if category not in CATEGORIES:
        raise ValueError("Unsupported business table")
    row_id = row_id if row_id is not None else row.get("row_id")
    if row_id is None or not str(row_id).strip():
        raise ValueError("Database row_id is required; display ID is not a primary key")
    resolver = resolver or CanonicalResolver()
    local = f"record:{category}:{row_id}"
    builder = GraphBuilder(scope_key=local, submission_id=None, pipeline_version="db-graph-mapper-1",
                           policy_version="ai-reader-policy", origin="database_row")
    values = logical_record(category, row)
    builder.node(local, "record", dict(category=category, row_id=str(row_id), logical_record=values))
    sources = {}
    for field in values:
        payload = dict(source_type="database_row", document_id=None, submission_id=None,
                       table_name=category, row_id=str(row_id), page=None, section=None,
                       figure_or_table=None, quote="", char_start=None, char_end=None,
                       precision="row", locator_status="verified", logical_field=field)
        source_id = stable_id("source:database_row", payload)
        sources[field] = builder.source(dict(source_id=source_id, **payload))

    def relate(node, predicate, fields):
        node_id, kind, payload = node
        builder.node(node_id, kind, payload)
        source_ids = [sources[field] for field in fields if field in sources]
        builder.edge(local, predicate, node_id, context_key=local, source_ids=source_ids)
        if kind in {"gene", "taxon", "rna"}:
            builder.link(local, node_id, kind, source_ids=source_ids, resolution_status="resolved")
        return node_id

    taxon_id = relate(resolver.taxon(values.get("pest_taxonomy_id"), values.get("target_pest"), local_scope=local),
                      "RECORD_HAS_TAXON", ["target_pest", "pest_taxonomy_id"])
    for label in _gene_parts(values.get("target_gene"))[1]:
        relate(resolver.gene(label, taxon_scope=taxon_id, local_scope=local), "RECORD_HAS_GENE", ["target_gene", "pest_taxonomy_id"])
    sequence = canonical_sequence(values.get("rna_sequence"))
    if sequence:
        builder.node(sequence[0], "rna", sequence[1])
        builder.link(local, sequence[0], "rna", source_ids=[sources["rna_sequence"]], resolution_status="resolved")
    return builder.finish(projection_refs=[], internal_result={})
