from __future__ import annotations

import json
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_reader_pipeline.contract import build_contract


REGISTRY = json.loads(
    (BACKEND_DIR / "config" / "schema_registry.json").read_text(encoding="utf-8")
)


def test_identity_separates_gene_combinations_and_keeps_protocols_as_variants():
    result = build_contract(
        [
            {
                "category": "sigs",
                "target_gene": "MpAQP1 + MpSUC1",
                "rna_sequence": "AUGC",
                "dosage": "1 ug",
            },
            {
                "category": "sigs",
                "target_gene": "MpSUC1; MpAQP1",
                "rna_sequence": "ATGC",
                "dosage": "2 ug",
            },
            {
                "category": "sigs",
                "target_gene": "MpAQP1 + MpST4",
                "rna_sequence": "AUGC",
                "dosage": "1 ug",
            },
            {
                "category": "sigs",
                "target_gene": "MpAQP1 + MpSUC1 + MpST4",
                "rna_sequence": "AUGC",
                "dosage": "1 ug",
            },
        ],
        field_registry=REGISTRY,
    )

    assert len(result.entries) == 3
    assert len(result.evidence_variants) == 4
    assert result.evidence_variants[0]["entry_id"] == result.evidence_variants[1]["entry_id"]
    assert result.evidence_variants[2]["entry_id"] != result.evidence_variants[0]["entry_id"]
    assert result.evidence_variants[3]["entry_id"] != result.evidence_variants[0]["entry_id"]


def test_gate_blocks_only_outcomes_with_an_explicit_wrong_owner():
    result = build_contract(
        [
            {
                "category": "sigs",
                "target_gene": "MpAQP1 + MpSUC1",
                "rna_sequence": "AUGC",
                "dosage": "1 ug",
                "relative_mrna_level": "0.25 of control",
                "phenotypic_result": "reduced fecundity",
                "owner_binding": {
                    "target_genes": ["MpAQP1"],
                    "measured_genes": ["MpAQP1"],
                    "source_quote": "MpAQP1 alone reduced fecundity.",
                },
            }
        ],
        field_registry=REGISTRY,
        candidate_contexts=[{
            "source_window": "MpAQP1 alone reduced fecundity.",
        }],
    )

    projection = result.projections[0]
    assert projection["record"]["Target Gene"] == "MpAQP1 + MpSUC1"
    assert projection["record"]["Dosage"] == "1 ug"
    assert "Relative mRNA Level" not in projection["record"]
    assert "Phenotypic Result" not in projection["record"]
    assert projection["validation_status"] == "needs_review"
    assert any(
        item["level"] == "hard"
        and item["reason"] == "explicit_result_owner_mismatch"
        and item["action"] == "drop_contradictory_outcome_fields"
        for item in result.gate_decisions
    )


def test_owner_mismatch_without_grounded_quote_is_soft_review_not_hard_block():
    result = build_contract(
        [{
            "category": "sigs",
            "target_gene": "GeneA + GeneB",
            "rna_sequence": "AUGC",
            "phenotypic_result": "reduced survival",
            "owner_binding": {
                "target_genes": ["GeneA"],
                "measured_genes": [],
                "source_quote": "A paraphrase not present in the source.",
            },
        }],
        field_registry=REGISTRY,
        candidate_contexts=[{"source_window": "The combined treatment reduced survival."}],
    )

    assert result.projections[0]["record"]["Phenotypic Result"] == "reduced survival"
    matching = [
        item for item in result.gate_decisions
        if item["reason"] == "unverified_result_owner_mismatch"
    ]
    assert len(matching) == 1
    assert matching[0]["level"] == "soft"


def test_gate_retains_semantic_uncertainty_instead_of_rejecting_the_variant():
    result = build_contract(
        [
            {
                "category": "sigs",
                "target_gene": "MpAQP1 + MpSUC1",
                "duration": "8 days",
                "phenotypic_result": "reduced body weight",
            }
        ],
        field_registry=REGISTRY,
    )

    assert len(result.entries) == 1
    assert len(result.projections) == 1
    assert result.projections[0]["record"]["Duration"] == "8 days"
    assert result.projections[0]["record"]["Phenotypic Result"] == "reduced body weight"
    assert result.projections[0]["validation_status"] == "needs_review"
    reasons = {item["reason"] for item in result.gate_decisions}
    assert reasons == {"sequence_not_reported", "owner_binding_missing"}
    assert all(item["level"] == "soft" for item in result.gate_decisions)


def test_projection_normalizes_frozen_values_and_reports_suspended_fields():
    result = build_contract(
        [{
            "category": "sigs",
            "target_gene": "RyR",
            "rna_sequence": "AUGC",
            "rna_type": "double-stranded RNA",
            "pest_developmental_stage": "third instar larvae",
            "gene_type": "ion channel",
        }],
        field_registry=REGISTRY,
    )

    record = result.projections[0]["record"]
    assert record["RNA Type"] == "dsRNA"
    assert record["Pest Developmental Stage"] == "Larva/Nymph (3rd instar)"
    assert "Gene Type" not in record
    assert any(
        item["field"] == "Gene Type"
        and item["reason"] == "field_suspended"
        and item["gate_level"] == "allow"
        for item in result.field_rejections
    )


def test_never_propagates_fields_between_variants_or_entries():
    result = build_contract(
        [
            {
                "category": "sigs",
                "target_gene": "GeneA + GeneB",
                "rna_sequence": "AUGC",
                "dosage": "1 ug",
                "phenotypic_result": "reduced survival",
            },
            {
                "category": "sigs",
                "target_gene": "GeneA + GeneC",
                "rna_sequence": "AUGC",
                "dosage": "2 ug",
                "relative_mrna_level": "0.3 of control",
            },
        ],
        field_registry=REGISTRY,
    )

    first, second = (item["record"] for item in result.projections)
    assert first["Dosage"] == "1 ug"
    assert "Relative mRNA Level" not in first
    assert second["Dosage"] == "2 ug"
    assert "Phenotypic Result" not in second


def test_noncanonical_source_value_is_soft_reviewed_not_treated_as_record_failure():
    result = build_contract(
        [{
            "category": "sigs",
            "target_gene": "RyR",
            "rna_sequence": "AUGC",
            "rna_type": "long hairpin dsRNA construct",
        }],
        field_registry=REGISTRY,
    )

    assert len(result.evidence_variants) == 1
    assert "RNA Type" not in result.projections[0]["record"]
    assert result.projections[0]["validation_status"] == "needs_review"
    assert result.evidence_variants[0]["unprojected_fields"] == [{
        "field": "RNA Type",
        "raw_value": "long hairpin dsRNA construct",
        "reason": "unsupported_rna_type",
        "gate_level": "soft",
    }]


def test_explicit_relative_level_arithmetic_contradiction_is_hard_blocked():
    result = build_contract(
        [{
            "category": "sigs",
            "target_gene": "GeneA + GeneB + GeneC",
            "rna_sequence": "AUGC",
            "relative_mrna_level": "relative expression 0.25; reduced by 25%",
            "owner_binding": {
                "target_genes": ["GeneA", "GeneB", "GeneC"],
                "measured_genes": [],
                "source_quote": "relative expression was 0.25",
            },
        }],
        field_registry=REGISTRY,
    )

    assert "Relative mRNA Level" not in result.projections[0]["record"]
    assert any(
        item["level"] == "hard"
        and item["reason"] == "relative_level_reduction_arithmetic_conflict"
        for item in result.gate_decisions
    )


def test_measured_gene_keeps_equal_values_as_distinct_variants_of_one_entry():
    base = {
        "category": "sigs",
        "target_gene": "GeneA + GeneB + GeneC",
        "rna_sequence": "AUGC",
        "relative_mrna_level": "0.25 of control",
    }
    result = build_contract(
        [
            {
                **base,
                "owner_binding": {
                    "target_genes": ["GeneA", "GeneB", "GeneC"],
                    "measured_genes": ["GeneA"],
                    "source_quote": "GeneA was 0.25 of control.",
                },
            },
            {
                **base,
                "owner_binding": {
                    "target_genes": ["GeneA", "GeneB", "GeneC"],
                    "measured_genes": ["GeneB"],
                    "source_quote": "GeneB was 0.25 of control.",
                },
            },
        ],
        field_registry=REGISTRY,
    )

    assert len(result.entries) == 1
    assert len(result.evidence_variants) == 2
    assert result.evidence_variants[0]["owner_binding"]["measured_genes"] == ["GeneA"]
    assert result.evidence_variants[1]["owner_binding"]["measured_genes"] == ["GeneB"]
