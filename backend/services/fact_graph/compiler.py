"""Compile CPR into a paper-local graph without I/O or business-table writes."""
from __future__ import annotations

import re

from services.ai_reader_pipeline.cpr import migrate_to_cpr_v2
from services.ai_reader_pipeline.contract import SUPPORTED_CATEGORIES, _gene_parts, _sequence_identity
from .entities import CanonicalResolver, canonical_sequence
from .fields import logical_record, metadata
from .schema import GraphBuilder, stable_id, variant_node_id


def _index(items, field):
    indexed = {}
    for item in items:
        key = str(item.get(field) or "")
        if not key or key in indexed:
            raise ValueError(f"Missing or duplicate {field}")
        indexed[key] = item
    return indexed


def _blocked(variant):
    return any(item.get("reason") == "explicit_result_owner_mismatch"
               for item in variant.get("gate_decisions", [])) or "outcome_fields_blocked_owner_mismatch" in variant.get("review_flags", [])


def compile_reader_graph(result, *, submission_id, document_sha256=None, resolver=None):
    if result.get("schema_version") != "ai-reader-entry-evidence":
        raise ValueError("Graph compiler requires ai-reader-entry-evidence")
    if not isinstance(submission_id, int) or isinstance(submission_id, bool) or submission_id <= 0:
        raise ValueError("A positive submission_id is required")
    cpr = migrate_to_cpr_v2(result, submission_id=submission_id)
    resolver = resolver or CanonicalResolver(cpr.get("canonical_gene_resolutions") or [])
    if resolver.records:
        cpr["canonical_gene_resolutions"] = resolver.records
    builder = GraphBuilder(scope_key=f"submission:{submission_id}", submission_id=submission_id,
                           pipeline_version=str(cpr.get("pipeline_version") or "ai-reader-pipeline"),
                           policy_version=str(cpr.get("policy_version") or "ai-reader-policy"), origin="reader")
    entries = _index(cpr.get("entries", []), "entry_id")
    variants = _index(cpr.get("evidence_variants", []), "evidence_variant_id")
    projections = _index(cpr.get("db_projections", []), "projection_id")
    experiments = _index(cpr.get("experiments", []), "experiment_id")
    arms = _index(cpr.get("arms", []), "arm_id")
    for arm in arms.values():
        if arm.get("experiment_id") not in experiments:
            raise ValueError("Arm references unknown experiment")
        if arm.get("control_arm_id"):
            control = arms.get(arm["control_arm_id"], {})
            if control.get("role") != "control" or control.get("experiment_id") != arm["experiment_id"] or control is arm:
                raise ValueError("Arm references invalid control")
    _index(cpr.get("measurements", []), "measurement_id")
    sha = str(document_sha256 or cpr.get("document_sha256") or str(cpr.get("document_id", "")).removeprefix("sha256:")).lower()
    hash_verified = bool(re.fullmatch("[a-f0-9]{64}", sha))
    if document_sha256 and not hash_verified:
        raise ValueError("Invalid document SHA256")
    declared_sha = str(cpr.get("document_id", "")).removeprefix("sha256:").lower()
    if document_sha256 and re.fullmatch("[a-f0-9]{64}", declared_sha) and declared_sha != sha:
        raise ValueError("Document SHA256 disagrees with Reader source identity")
    if hash_verified:
        cpr["document_sha256"] = sha
    if not hash_verified:
        # A legacy document identifier is not claimed to be a PDF content hash.
        sha = stable_id("legacy", {"document_id": cpr.get("document_id", ""), "submission_id": submission_id}).split(":", 1)[1]
    document = builder.node(f"document:{submission_id}:{sha}", "document", dict(
        document_id=cpr.get("document_id", ""), sha256=sha if hash_verified else None,
        identity_status="content_hash" if hash_verified else "legacy_provisional",
        publication=cpr.get("publication") or {},
        author_claims=cpr.get("author_claims") or [],
        review_flags=[] if hash_verified else ["document_content_hash_missing"]))
    source_by_field = {}
    source_by_variant = {}
    for source in cpr.get("source_locators", []):
        if source.get("source_type") != "paper":
            raise ValueError("Reader source must be a paper locator")
        if source.get("submission_id") != submission_id or source.get("document_id", "") != cpr.get("document_id", ""):
            raise ValueError("Source document/submission scope mismatch")
        source_id = builder.source(source)
        variant_id = str(source.get("evidence_variant_id") or "")
        if variant_id and variant_id not in variants:
            raise ValueError("Source references unknown evidence variant")
        source_by_variant.setdefault(variant_id, []).append(source_id)
        source_by_field.setdefault((variant_id, source.get("logical_field")), []).append(source_id)

    for measurement in cpr.get("measurements", []):
        variant_id = measurement.get("evidence_variant_id")
        for source_id in measurement.get("source_ids") or []:
            source = builder.sources.get(source_id)
            if not source or source.get("evidence_variant_id") not in (None, "", variant_id):
                raise ValueError("Measurement source binding mismatch")
            source_by_variant.setdefault(variant_id, []).append(source_id)

    for entry_id, entry in entries.items():
        builder.node(f"entry:{submission_id}:{entry_id}", "entry", dict(entry, identity_scope="submission",
                     provisional=entry.get("sequence_status") != "reported_exact"))
        sources = [sid for vid, variant in variants.items() if variant.get("entry_id") == entry_id
                   for sid in source_by_variant.get(vid, [])]
        builder.edge(document, "DOCUMENT_HAS_ENTRY", f"entry:{submission_id}:{entry_id}",
                     context_key=document, source_ids=sources)

    for variant_id, variant in variants.items():
        entry_id = variant.get("entry_id")
        if entry_id not in entries:
            raise ValueError("Variant references unknown entry")
        category = variant.get("category", "uncertain")
        if category not in SUPPORTED_CATEGORIES:
            raise ValueError("Unsupported Reader category")
        local = variant_node_id(submission_id, variant_id)
        values = logical_record(category, variant.get("record") or {})
        entry = entries[entry_id]
        if _gene_parts(entry.get("target_genes"))[0] != _gene_parts(values.get("target_gene"))[0]:
            raise ValueError("Entry and variant target gene identity disagree")
        entry_sequence, entry_status = _sequence_identity(entry.get("rna_sequence"))
        record_sequence, record_status = _sequence_identity(values.get("rna_sequence"))
        if entry.get("sequence_status") == "reported_exact" and (
            entry_status != "reported_exact" or record_status != "reported_exact" or entry_sequence != record_sequence
        ):
            raise ValueError("Entry and variant RNA sequence identity disagree")
        all_sources = source_by_variant.get(variant_id, [])
        flags = list(variant.get("review_flags") or [])
        if any(builder.sources[sid].get("precision") in {"page", "unresolved"} or
               builder.sources[sid].get("locator_status") != "verified" for sid in all_sources) or not all_sources:
            flags = sorted(set(flags) | {"field_source_precision_limited"})
        payload = {k: variant.get(k) for k in ("entry_id", "evidence_variant_id", "category", "record", "gate_decisions")}
        payload.update(logical_record=values, identity_scope="submission", review_flags=flags,
                       validation_status="needs_review" if flags else variant.get("validation_status", "needs_review"))
        builder.node(local, "variant", payload)
        builder.edge(f"entry:{submission_id}:{entry_id}", "ENTRY_HAS_VARIANT", local,
                     context_key=document, source_ids=all_sources)
        for source_id in all_sources:
            builder.edge(local, "VARIANT_SUPPORTED_BY", source_id, context_key=local, source_ids=[source_id])

        def relate(predicate, node, fields):
            node_id, kind, node_payload = node
            builder.node(node_id, kind, node_payload)
            sources = sorted({sid for field in fields for sid in source_by_field.get((variant_id, field), [])})
            builder.edge(local, predicate, node_id, context_key=local, source_ids=sources,
                         payload=dict(validation_status=payload["validation_status"], review_flags=flags))
            if kind in {"gene", "taxon", "rna"}:
                builder.link(local, node_id, kind, source_ids=sources, resolution_status="resolved")
            return node_id

        taxon = resolver.taxon(values.get("pest_taxonomy_id"), values.get("target_pest"), local_scope=local)
        taxon_id = relate("VARIANT_TARGETS_PEST", taxon, ["target_pest", "pest_taxonomy_id"])
        for label in entries[entry_id].get("target_genes", []):
            relate("VARIANT_TARGETS_GENE", resolver.gene(label, taxon_scope=taxon_id, local_scope=local), ["target_gene", "pest_taxonomy_id"])
        sequence = canonical_sequence(values.get("rna_sequence"))
        if sequence:
            relate("VARIANT_USES_SEQUENCE", (sequence[0], "rna", sequence[1]), ["rna_sequence"])
        fields = metadata(category)
        conditions = {field: value for field, value in values.items()
                      if "effect" not in fields[field].get("roles", [])
                      and field not in {"target_gene", "target_pest", "pest_taxonomy_id", "rna_sequence", "reference", "notes"}}
        if conditions:
            # A condition describes this reported variant; it does not assert an
            # experimentally established arm or comparison that was not extracted.
            condition_payload = dict(evidence_variant_id=variant_id, submission_id=submission_id, fields=conditions)
            relate("VARIANT_HAS_CONDITION", (stable_id("condition", condition_payload), "condition", condition_payload), conditions)

    for measurement in cpr.get("measurements", []):
        if measurement.get("arm_id") is not None and measurement["arm_id"] not in arms:
            raise ValueError("Measurement references unknown arm")
        if measurement.get("experiment_id") is not None and measurement["experiment_id"] not in experiments:
            raise ValueError("Measurement references unknown experiment")
        arm = arms.get(measurement.get("arm_id"))
        experiment_id = arm.get("experiment_id") if arm else measurement.get("experiment_id")
        if arm and measurement.get("experiment_id") not in (None, experiment_id):
            raise ValueError("Measurement and arm experiment disagree")
        variant_id = measurement.get("evidence_variant_id")
        if variant_id not in variants:
            raise ValueError("Measurement references unknown variant")
        if _blocked(variants[variant_id]) or not measurement.get("usable", True):
            continue
        field = measurement.get("logical_field")
        if "effect" not in metadata(variants[variant_id].get("category", "uncertain")).get(field, {}).get("roles", []):
            raise ValueError("Measurement must use a registry effect field")
        record_value = logical_record(variants[variant_id]["category"], variants[variant_id].get("record") or {}).get(field)
        if record_value != measurement.get("value"):
            raise ValueError("Measurement and curated record value disagree")
        local = variant_node_id(submission_id, variant_id)
        source_ids = sorted(set(measurement.get("source_ids") or source_by_field.get((variant_id, field), [])))
        for source_id in source_ids:
            source = builder.sources.get(source_id)
            if not source or source.get("evidence_variant_id") not in (None, "", variant_id) or source.get("logical_field") not in (None, "", field):
                raise ValueError("Measurement source binding mismatch")
        if arm or experiment_id:
            # Explicit context is a deterministic CPR projection, not a newly
            # inferred experiment or an extension of the predicate vocabulary.
            context = dict(evidence_variant_id=variant_id, submission_id=submission_id,
                           experiment_id=experiment_id, experiment=experiments[experiment_id])
            if arm:
                context.update(arm_id=arm["arm_id"], arm=arm)
                if arm.get("control_arm_id"):
                    context["control_arm"] = arms[arm["control_arm_id"]]
            context_sources = sorted(set(source_ids) | set((arm or {}).get("source_ids") or []) |
                                     set(context.get("control_arm", {}).get("source_ids") or []) |
                                     set(experiments[experiment_id].get("source_ids") or []))
            condition = builder.node(stable_id("condition", context), "condition", context)
            builder.edge(local, "VARIANT_HAS_CONDITION", condition, context_key=local, source_ids=context_sources)
        outcome_payload = dict(measurement, submission_id=submission_id, source_ids=source_ids,
                               review_flags=sorted(set(measurement.get("review_flags") or [])))
        identity = {key: value for key, value in outcome_payload.items()
                    if key not in {"source_ids", "review_flags", "validation_status", "usable"}}
        outcome = builder.node(stable_id("outcome", identity), "outcome", outcome_payload)
        builder.edge(local, "VARIANT_REPORTS_OUTCOME", outcome, context_key=local,
                     source_ids=source_ids,
                     payload=dict(validation_status=measurement.get("validation_status", "needs_review"),
                                  review_flags=measurement.get("review_flags") or []))

    for projection in projections.values():
        variant_id = projection.get("evidence_variant_id")
        if variant_id not in variants or projection.get("entry_id") != variants[variant_id].get("entry_id"):
            raise ValueError("Projection has conflicting entry/variant ownership")
        variant = variants[variant_id]
        if projection.get("category") != variant.get("category") or logical_record(variant["category"], projection.get("record") or {}) != logical_record(variant["category"], variant.get("record") or {}):
            raise ValueError("Table and graph projection fields disagree")
    # Projections are audit references, never pretend they are inserted DB rows.
    return builder.finish(internal_result=cpr, projection_refs=list(projections.values()))
