"""Field table: which database column each field writes to, and which tables allow it.

This is the single source of truth. The prompt, the validator and the assembler all
read it, so a field cannot be allowed in one place and written in another.

Rules encoded here, straight from schema_registry.json:
  * fields under EVERY are present in all five tables;
  * a field under one table exists only there, and a record of another category
    must not carry it (for example Transgenic Plant belongs to higs only).
"""

from __future__ import annotations

TABLES = ("sigs", "higs", "migs", "vigs", "others")

# Fields every table has.
EVERY = {
    "category": "Category",
    "target_pest": "Target Pest",
    "pest_order": "Pest Order",
    "pest_developmental_stage": "Pest Developmental Stage",
    "target_gene": "Target Gene",
    "gene_type": "Gene Type",
    "gene_function": "Gene Function",
    "rna_type": "RNA Type",
    "rna_production_method": "RNA Production Method",
    "rna_sequence": "RNA Pesticide sequence",
    "rna_length": "RNA Length",
    "experimental_environment": "Experimental Environment",
    "duration": "Duration",
    "phenotype": "Phenotype",
    "phenotypic_result": "Phenotypic Result",
    "relative_mrna_level": "Relative mRNA Level",
    "reference": "Reference",
    "notes": "Notes",
}

# Fields that exist only in one table.
ONLY = {
    "sigs": {
        "delivery_material": "Delivery Material",
        "feeding_material": "Feeding Material",
        "dosage": "Dosage",
        "accession": "Accession",
    },
    "higs": {
        "transgenic_plant": "Transgenic Plant",
        "transformation_method": "Transformation Method",
        "expression_system": "Expression System",
        "vector": "Vector",
        "transgenic_site": "Transgenic  Site",
        "accession": "Accession",
    },
    "migs": {
        "microbe": "Microbe",
        "microbe_category": "Microbe Category",
        "vector": "Vector",
        "yield": "Yield",
        "feeding_material": "Feeding Material",
        "dosage": "Dosage",
        "application_method": "Application Method",
        "accession": "Accession",
    },
    "vigs": {
        "virus": "Virus",
        "vector": "Vector",
        "target_mrna_sequence": "Target mRNA Sequence",
        "feeding_material": "Feeding Material",
        "application_method": "Application Method",
    },
    "others": {
        "delivery_material": "Delivery Material",
        "feeding_material": "Feeding Material",
        "dosage": "Dosage",
        "application_method": "Application Method",
        "accession": "Accession",
    },
}

# field -> {column, tables}
FIELD_SPEC: dict[str, dict] = {
    field: {"column": column, "tables": frozenset(TABLES)}
    for field, column in EVERY.items()
}
for _table, _fields in ONLY.items():
    for _field, _column in _fields.items():
        entry = FIELD_SPEC.setdefault(_field, {"column": _column, "tables": frozenset()})
        entry["tables"] = entry["tables"] | {_table}

FIELDS: tuple[str, ...] = tuple(FIELD_SPEC)
COLUMNS: dict[str, str] = {field: spec["column"] for field, spec in FIELD_SPEC.items()}

# Fields with no enum but a fixed shape worth describing in the prompt.
NOTES = {
    "category": "how the pest finally meets the RNA: sigs, higs, migs, vigs or others",
    "gene_type": "the process category the paper puts the gene in, not a sentence",
    "gene_function": "one sentence about what the gene product does, not a category",
    "pest_developmental_stage": "Egg, Larva/Nymph, Pupa or Adult",
    "rna_type": "dsRNA, siRNA, hpRNA or miRNA",
}


def allowed_for(category: str) -> frozenset[str]:
    """Fields a record of this category may carry."""
    category = (category or "").strip().casefold()
    allowed = set(EVERY)
    allowed.update(ONLY.get(category, {}))
    return frozenset(allowed)


def prompt_field_list() -> str:
    """Field list for the prompt, grouped by the tables that accept it."""
    lines = ["Allowed record fields (omit a field when the paper does not state it):"]
    lines.append("In every table: " + ", ".join(sorted(EVERY)))
    shared: dict[tuple[str, ...], list[str]] = {}
    for table in TABLES:
        for field in ONLY.get(table, {}):
            tables = tuple(sorted(FIELD_SPEC[field]["tables"]))
            shared.setdefault(tables, []).append(field)
    for tables, fields in sorted(shared.items(), key=lambda item: item[0]):
        lines.append(f"Only for {', '.join(tables)}: " + ", ".join(sorted(set(fields))))
    lines.append(
        "A field listed for one table must not appear in a record of another category.")
    for field, note in NOTES.items():
        lines.append(f'"{field}": {note}.')
    return "\n".join(lines)
