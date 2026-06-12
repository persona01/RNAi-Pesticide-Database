from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import VALID_TABLES
from schema_service import get_table_columns

from .contracts import TOOL_PARAM_MODELS
from .tool_specs import TOOL_SPEC_REGISTRY, assert_tool_spec_coverage


ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "config" / "schema_registry.json"

TABLE_GROUPS = {
    "all_rnai_tables": ("sigs", "higs", "migs", "vigs", "others"),
    "effect_tables": ("sigs", "higs", "migs", "vigs", "others"),
    "delivery_tables": ("sigs", "higs", "migs", "others"),
    "plant_host_tables": ("higs",),
    "microbe_host_tables": ("migs",),
    "virus_host_tables": ("vigs",),
    "reference_tables": ("sigs", "higs", "migs", "vigs", "others"),
}

EXTRA_COLUMNS = {
    "id": ("ID",),
    "rna_production_method": ("RNA Production Method",),
    "mrna_sequence": ("mRNA Sequence",),
    "target_mrna_sequence": ("Target mRNA Sequence",),
    "mfe_secondary_structure": ("MFE Secondary Structure",),
    "centroid_secondary_structure": ("Centroid Secondary Structure",),
    "genbank_accession": ("GenBank/Accession", "GenBank Accession"),
}

TEXT_FIELDS = frozenset({
    "gene_function", "phenotypic_result", "notes", "reference", "dosage", "duration",
    "relative_mrna_level", "rna_sequence", "mrna_sequence", "target_mrna_sequence",
    "mfe_secondary_structure", "centroid_secondary_structure",
})
EFFECT_FIELDS = frozenset({
    "knockdown_efficiency", "relative_mrna_level", "rnai_efficiency_on_phenotype",
    "phenotypic_result",
})
CONTEXT_FIELDS = (
    "id", "target_pest", "target_gene", "gene_type", "gene_function", "rna_type",
    "dosage", "duration", "knockdown_efficiency", "relative_mrna_level", "phenotype",
    "rnai_efficiency_on_phenotype", "phenotypic_result", "reference", "doi",
)
OPERATORS = ("eq", "ne", "in", "gt", "gte", "lt", "lte")


@dataclass(frozen=True)
class FieldSpec:
    concept: str
    columns_by_table: dict[str, str]
    data_type: str
    enums: tuple[str, ...]
    roles: tuple[str, ...]


class V16EvidenceCatalog:
    def __init__(
        self,
        registry_path: Path | None = None,
        table_columns: dict[str, list[str]] | None = None,
        *,
        strict_registry: bool = True,
    ):
        registry = json.loads((registry_path or REGISTRY_PATH).read_text(encoding="utf-8"))
        assert_tool_spec_coverage()
        physical = table_columns if table_columns is not None else get_table_columns()
        self.table_columns = {
            table: tuple(str(column) for column in physical.get(table, ()))
            for table in sorted(VALID_TABLES)
        }
        self.table_groups = {
            name: tuple(table for table in tables if table in self.table_columns)
            for name, tables in TABLE_GROUPS.items()
        }
        self.fields, missing = self._compile_fields(registry)
        if strict_registry and missing:
            raise ValueError(f"schema_registry fields absent from physical schema: {sorted(missing)}")
        if any(not value for value in self.table_groups.values()):
            raise ValueError("v16 table group resolved to zero physical tables")

    def _compile_fields(self, registry: dict) -> tuple[dict[str, FieldSpec], set[str]]:
        fields: dict[str, FieldSpec] = {}
        missing: set[str] = set()
        for concept, meta in registry.get("base_fields", {}).items():
            column = str(meta.get("db_column") or concept)
            mapping = {table: column for table, columns in self.table_columns.items() if column in columns}
            if not mapping:
                missing.add(concept)
                continue
            enums = tuple(meta.get("enums") or ())
            roles = tuple(meta.get("roles") or (("enum",) if enums else ("value",)))
            fields[concept] = FieldSpec(
                concept, mapping, str(meta.get("type") or "string"), enums, roles,
            )
        for table, entries in registry.get("specific_fields", {}).items():
            for concept, meta in entries.items():
                column = str(meta.get("db_column") or concept)
                if column not in self.table_columns.get(table, ()):
                    missing.add(f"{table}.{concept}")
                    continue
                existing = fields.get(concept)
                mapping = dict(existing.columns_by_table) if existing else {}
                mapping[table] = column
                enums = tuple(meta.get("enums") or ())
                roles = tuple(meta.get("roles") or (("enum",) if enums else ("value",)))
                fields[concept] = FieldSpec(
                    concept, mapping, str(meta.get("type") or "string"), enums, roles,
                )
        for concept, candidates in EXTRA_COLUMNS.items():
            mapping = {}
            for table, columns in self.table_columns.items():
                match = next((candidate for candidate in candidates if candidate in columns), None)
                if match:
                    mapping[table] = match
            if mapping:
                roles = ("effect",) if concept in EFFECT_FIELDS else ("value",)
                fields[concept] = FieldSpec(concept, mapping, "string", (), roles)
        return fields, missing

    def planner_view(self) -> dict[str, Any]:
        return self.planner_compact_view()

    def planner_compact_view(self) -> dict[str, Any]:
        by_role: dict[str, list[str]] = {}
        enums = {}
        types = {}
        for spec in sorted(self.fields.values(), key=lambda item: item.concept):
            for role in spec.roles:
                by_role.setdefault(role, []).append(spec.concept)
            if spec.enums:
                enums[spec.concept] = spec.enums
            if spec.data_type != "string":
                types[spec.concept] = spec.data_type
        return {
            "tools": TOOL_SPEC_REGISTRY.planner_cards(),
            "argument_contract": "scope is the only constraint container; limit carries requested count",
            "fields_by_role": by_role,
            "field_enums": enums,
            "non_string_types": types,
            "text_fields": sorted(TEXT_FIELDS & self.fields.keys()),
            "table_groups": sorted(self.table_groups),
        }

    def gate_view(self) -> dict[str, Any]:
        return {
            "tools": {name: model.model_json_schema() for name, model in TOOL_PARAM_MODELS.items()},
            "fields": tuple(sorted(self.fields)),
            "table_groups": tuple(sorted(self.table_groups)),
            "operators": OPERATORS,
            "text_fields": tuple(sorted(TEXT_FIELDS)),
            "effect_fields": tuple(sorted(EFFECT_FIELDS)),
        }

    def executor_view(self) -> dict[str, Any]:
        return {
            "table_groups": self.table_groups,
            "fields": {
                name: {
                    "columns_by_table": spec.columns_by_table,
                    "type": spec.data_type,
                    "enums": spec.enums,
                    "roles": spec.roles,
                }
                for name, spec in self.fields.items()
            },
            "context_fields": CONTEXT_FIELDS,
        }

    def supports(self, concept: str, table_group: str) -> bool:
        spec = self.fields.get(concept)
        return bool(spec and set(spec.columns_by_table) & set(self.table_groups.get(table_group, ())))

    def execution_tables(self, concepts: set[str], table_group: str) -> tuple[str, ...]:
        return tuple(
            table for table in self.table_groups.get(table_group, ())
            if all(table in self.fields[concept].columns_by_table for concept in concepts)
        )

    def column(self, concept: str, table: str) -> str:
        return self.fields[concept].columns_by_table[table]

    def assert_planner_view_is_opaque(self):
        rendered = json.dumps(self.planner_compact_view(), ensure_ascii=False)
        forbidden = set(self.table_columns)
        forbidden.update(column for columns in self.table_columns.values() for column in columns)
        leaked = sorted(value for value in forbidden if value and value in rendered)
        if leaked:
            raise ValueError(f"planner view leaks physical schema: {leaked[:5]}")
