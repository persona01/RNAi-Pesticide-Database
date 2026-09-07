"""Single source of versioned DB projection policy.

Category is determined by the material that finally exposes the pest.  Upstream
production hosts and vectors never override an explicit final delivery route.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

FINAL_EXPOSURE_CATEGORY_RULES = {
    "sigs": "External RNA applied by injection, immersion, spray, plant uptake, diet, or another direct route.",
    "higs": "Pest consumes a stable or transient RNA-expressing plant tissue.",
    "migs": "A live engineered microbe is the final RNA carrier presented to the pest.",
    "vigs": "An infectious viral vector is the final agent exposing the subject to RNAi.",
}


def _policy_text(values: Mapping[str, Any], *fields: str) -> str:
    return " ".join(str(values.get(field) or "").strip().casefold() for field in fields)


def final_exposure_category(values: Mapping[str, Any], *, raw_category: str = "") -> str:
    """Return the DB category from final pest exposure, never production context."""
    route = _policy_text(values, "application_method", "final_exposure_route", "delivery_method")
    delivery = _policy_text(values, "delivery_material", "feeding_material")
    plant = _policy_text(values, "transgenic_plant")
    microbe = _policy_text(values, "microbe")
    virus = _policy_text(values, "virus")

    direct_route_terms = (
        "inject", "microinject", "immer", "soak", "dip", "spray", "foliar",
        "topical", "petiole", "uptake", "absorption",
    )
    if any(term in route for term in direct_route_terms):
        # Purified RNA delivered through a plant/petiole remains direct external
        # RNA.  A named upstream host/vector cannot override this final route.
        return "sigs"

    viral_final = any(term in route for term in ("viral", "virus infection", "infected with virus"))
    viral_final = viral_final or (
        bool(virus)
        and any(term in f"{virus} {delivery}" for term in ("infectious", "virion", "virus supernatant"))
    )
    if viral_final:
        return "vigs"

    delivery_material = _policy_text(values, "delivery_material")
    feeding_material = _policy_text(values, "feeding_material")
    plant_named_tissue = any(
        term in plant for term in ("leaf", "leaves", "root", "tissue", "phloem")
    )
    plant_signal = any(
        term in plant for term in ("transgenic", "stable", "transient", "expressing", "hprna", "hairpin")
    )
    plant_feeding_evidence = any(
        term in feeding_material
        for term in ("transgenic", "expressing", "plant tissue", "plant leaf", "plant leaves", "plant feeding")
    )
    plant_route_evidence = any(
        term in f"{delivery_material} {route}"
        for term in ("transgenic", "expressing", "plant tissue", "plant uptake", "plant feeding")
    )
    plant_final = bool(plant) and plant_signal and (
        plant_named_tissue
        or plant_feeding_evidence
        or plant_route_evidence
        or any(term in route for term in ("feed", "oral", "leaf", "plant uptake"))
    )
    if plant_final and "purified" not in delivery:
        return "higs"

    microbial_final = bool(microbe) and any(
        term in f"{microbe} {delivery}"
        for term in ("live", "living", "engineered", "bacterial cells", "yeast", "microbial carrier")
    )
    if microbial_final:
        return "migs"

    if any(term in f"{route} {delivery}" for term in ("feed", "oral", "diet", "rna", "nanoparticle", "liposome")):
        return "sigs"

    normalized_raw = str(raw_category or "").strip().casefold()
    return normalized_raw if normalized_raw in {"sigs", "higs", "migs", "vigs", "others"} else "uncertain"

DATABASE_FIELD_MAP = {
    "target_pest": "Target Pest",
    "pest_order": "Pest Order",
    "pest_developmental_stage": "Pest Developmental Stage",
    "pest_taxonomy_id": "Pest Taxonomy ID",
    "target_gene": "Target Gene",
    "gene_type": "Gene Type",
    "gene_function": "Gene Function",
    "rna_type": "RNA Type",
    "rna_production_method": "RNA Production Method",
    "rna_sequence": "RNA Pesticide sequence",
    "mrna_sequence": "mRNA Sequence",
    "mfe_secondary_structure": "MFE Secondary Structure",
    "centroid_secondary_structure": "Centroid Secondary Structure",
    "rna_length": "RNA Length",
    "gc_content": "GC Content",
    "application_method": "Application Method",
    "delivery_material": "Delivery Material",
    "feeding_material": "Feeding Material",
    "dosage": "Dosage",
    "duration": "Duration",
    "experimental_environment": "Experimental Environment",
    "knockdown_efficiency": "Knockdown Efficiency",
    "relative_mrna_level": "Relative mRNA Level",
    "phenotype": "Phenotype",
    "phenotypic_result": "Phenotypic Result",
    "rnai_efficiency_on_phenotype": "RNAi Efficiency on Phenotype",
    "reference": "Reference",
    "notes": "Notes",
    "accession": "Accession",
    "virus": "Virus",
    "virus_taxonomy_id": "Virus Taxonomy ID",
    "microbe": "Microbe",
    "microbe_category": "Microbe Category",
    "microbe_taxonomy_id": "Microbe Taxonomy ID",
    "yield": "Yield",
    "transgenic_plant": "Transgenic Plant",
    "plant_taxonomy_id": "Plant Taxonomy ID",
    "transformation_method": "Transformation Method",
    "expression_system": "Expression System",
    "vector": "Vector",
    "transgenic_site": "Transgenic  Site",
    "target_mrna_sequence": "Target mRNA Sequence",
}

@lru_cache(maxsize=8)
def database_field_map_for_category(category: str) -> dict[str, str]:
    """Return only physical DB columns supported by a category table."""
    registry_path = Path(__file__).resolve().parents[2] / "config" / "schema_registry.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    result: dict[str, str] = {}
    for concept, metadata in registry.get("base_fields", {}).items():
        result[concept] = str(metadata.get("db_column") or concept)
    for concept, metadata in registry.get("specific_fields", {}).get(str(category or "").casefold(), {}).items():
        result[concept] = str(metadata.get("db_column") or concept)
    return result
