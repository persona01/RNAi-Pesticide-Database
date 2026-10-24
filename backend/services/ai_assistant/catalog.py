from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import VALID_TABLES
from schema_service import get_table_columns

from .contracts import FILTER_OPERATORS, TOOL_PARAM_MODELS
from .planner_intent_contract import SLOT_LEGEND, planner_global_slots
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
    "spray_induced_records": ("sigs",),
    "host_induced_records": ("higs",),
    "microbe_induced_records": ("migs",),
    "virus_induced_records": ("vigs",),
    "other_rnai_records": ("others",),
}

TABLE_GROUP_ALIASES = {
    "sigs": "spray_induced_records",
    "sigs data": "spray_induced_records",
    "spray induced gene silencing": "spray_induced_records",
    "spray-induced gene silencing": "spray_induced_records",
    "spray induced records": "spray_induced_records",
    "higs": "host_induced_records",
    "higs data": "host_induced_records",
    "host induced gene silencing": "host_induced_records",
    "host-induced gene silencing": "host_induced_records",
    "host induced records": "host_induced_records",
    "migs": "microbe_induced_records",
    "migs data": "microbe_induced_records",
    "microbe induced gene silencing": "microbe_induced_records",
    "microbe-induced gene silencing": "microbe_induced_records",
    "microbe induced records": "microbe_induced_records",
    "vigs": "virus_induced_records",
    "vigs data": "virus_induced_records",
    "virus induced gene silencing": "virus_induced_records",
    "virus-induced gene silencing": "virus_induced_records",
    "virus induced records": "virus_induced_records",
    "others table": "other_rnai_records",
    "other rnai records": "other_rnai_records",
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

EFFECT_FIELDS = frozenset({
    "knockdown_efficiency", "relative_mrna_level", "rnai_efficiency_on_phenotype",
    "phenotypic_result",
})
SEMANTIC_SOURCE_SETS = {
    "effect_evidence": {
        "effect": EFFECT_FIELDS,
        "text_search": frozenset({
            "dosage", "notes", "phenotypic_result", "relative_mrna_level",
        }),
    },
    "lc50_evidence": {
        "text_search": frozenset({
            "dosage", "notes", "phenotypic_result", "relative_mrna_level",
        }),
    },
}
CONTEXT_FIELDS = (
    "id", "target_pest", "target_gene", "gene_type", "gene_function", "rna_type",
    "dosage", "duration", "knockdown_efficiency", "relative_mrna_level", "phenotype",
    "rnai_efficiency_on_phenotype", "phenotypic_result", "reference",
)
EVIDENCE_ACTION_RE = re.compile(
    r"\b(data|records?|rows?|entries|pull up|show|list|find|search|database|evidence)\b",
    re.I,
)
LATIN_BINOMIAL_RE = re.compile(r"\b([A-Z][a-z]{2,}\s+[a-z]{2,})(?:\b|$)")
LATIN_BINOMIAL_STOPWORDS = frozenset({
    "can",
    "could",
    "would",
    "should",
    "how",
    "what",
    "which",
    "where",
    "when",
    "show",
    "list",
    "find",
    "pull",
})


@dataclass(frozen=True)
class FieldSpec:
    concept: str
    columns_by_table: dict[str, str]
    data_type: str
    enums: tuple[str, ...]
    roles: tuple[str, ...]
    aliases: tuple[str, ...] = ()
    semantic_domains: tuple[str, ...] = ()
    semantic_capabilities: tuple[str, ...] = ()
    distinction_group: str = ""
    default_projection: bool = False
    mention_aliases: tuple[str, ...] = ()


class EvidenceCatalog:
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
            raise ValueError("table group resolved to zero physical tables")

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
            semantics = meta.get("assistant_semantics") or {}
            aliases = tuple(str(item) for item in meta.get("aliases") or ())
            mention_aliases = tuple(
                str(item)
                for item in (
                    meta["mention_aliases"]
                    if "mention_aliases" in meta
                    else aliases
                )
            )
            fields[concept] = FieldSpec(
                concept, mapping, str(meta.get("type") or "string"), enums, roles,
                aliases,
                tuple(str(item) for item in semantics.get("domains") or ()),
                tuple(str(item) for item in semantics.get("capabilities") or ()),
                str(semantics.get("distinction_group") or ""),
                bool(semantics.get("default_projection", False)),
                mention_aliases,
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
                enums = tuple(meta.get("enums") or (existing.enums if existing else ()))
                roles = tuple(meta.get("roles") or (existing.roles if existing else (("enum",) if enums else ("value",))))
                aliases = tuple(dict.fromkeys((
                    *(existing.aliases if existing else ()),
                    *(str(item) for item in meta.get("aliases") or ()),
                )))
                local_mentions = (
                    meta["mention_aliases"]
                    if "mention_aliases" in meta
                    else meta.get("aliases") or ()
                )
                mention_aliases = tuple(dict.fromkeys((
                    *(existing.mention_aliases if existing else ()),
                    *(str(item) for item in local_mentions),
                )))
                semantics = meta.get("assistant_semantics") or {}
                fields[concept] = FieldSpec(
                    concept, mapping, str(meta.get("type") or "string"), enums, roles,
                    aliases,
                    tuple(str(item) for item in semantics.get("domains") or (
                        existing.semantic_domains if existing else ()
                    )),
                    tuple(str(item) for item in semantics.get("capabilities") or (
                        existing.semantic_capabilities if existing else ()
                    )),
                    str(semantics.get("distinction_group") or (
                        existing.distinction_group if existing else ""
                    )),
                    bool(semantics.get(
                        "default_projection",
                        existing.default_projection if existing else False,
                    )),
                    mention_aliases,
                )
        for concept, candidates in EXTRA_COLUMNS.items():
            existing = fields.get(concept)
            mapping = dict(existing.columns_by_table) if existing else {}
            for table, columns in self.table_columns.items():
                match = next((candidate for candidate in candidates if candidate in columns), None)
                if match:
                    mapping[table] = match
            if mapping:
                fields[concept] = FieldSpec(
                    concept,
                    mapping,
                    existing.data_type if existing else "string",
                    existing.enums if existing else (),
                    existing.roles if existing else ("value",),
                    existing.aliases if existing else (),
                    existing.semantic_domains if existing else (),
                    existing.semantic_capabilities if existing else (),
                    existing.distinction_group if existing else "",
                    existing.default_projection if existing else False,
                    existing.mention_aliases if existing else (),
                )
        return fields, missing

    def planner_compact_view(self) -> dict[str, Any]:
        by_role: dict[str, list[str]] = {}
        enums = {}
        types = {}
        for spec in sorted(self.fields.values(), key=lambda item: item.concept):
            for role in spec.roles:
                bucket = by_role.setdefault(role, [])
                if role == "value" and len(bucket) >= 24:
                    continue
                bucket.append(spec.concept)
            if spec.enums:
                enums[spec.concept] = spec.enums
            if spec.data_type != "string":
                types[spec.concept] = spec.data_type
        tools = TOOL_SPEC_REGISTRY.planner_cards()
        semantic_domains: dict[str, list[str]] = {}
        for spec in sorted(self.fields.values(), key=lambda item: item.concept):
            for domain in spec.semantic_domains:
                semantic_domains.setdefault(domain, []).append(spec.concept)
        return {
            "tools": tools,
            "slot_legend": {
                **SLOT_LEGEND,
            },
            "global_slots": planner_global_slots(),
            "argument_contract": {
                "scope_item": ("field_concept", "operator", "value|value_from"),
                "value_from": {
                    "planned": {
                        "tool_intent_id": "<planned tool intent id>",
                        "output": "<declared semantic output>",
                    },
                    "completed": {
                        "evidence_id": "<usable evidence id>",
                        "output": "<declared semantic output>",
                    },
                    "forbidden_keys": ("source", "path", "id", "tool_call_id"),
                },
            },
            "fields_by_role": by_role,
            "field_enums": enums,
            "non_string_types": types,
            "text_fields": list(self.fields_allowed_for_tool("text_field_search")),
            "semantic_domains": semantic_domains,
            "semantic_field_contract": {
                "explicit": "concepts;multi:ids",
                "semantic_domain": "domains;concepts?;multi:ids",
            },
            "table_groups": sorted(self.table_groups),
            "workbench_source_sets": ["selected_materials", "database_public"],
            "graph_query_contract": self.graph_query_contract(),
        }

    @staticmethod
    def graph_query_contract() -> dict[str, Any]:
        from services.data_association.planner import PATH_TEMPLATE_REGISTRY, logical_fields
        return {
            "table_groups": ["all_rnai_tables"],
            "scope_fields": sorted(logical_fields()),
            "strategy": "reseed",
            "path_templates": {
                key: {"anchor_types": sorted(value.anchor_types),
                      "target_types": sorted(value.target_types),
                      "anchor_operators": sorted(value.anchor_operators)}
                for key, value in PATH_TEMPLATE_REGISTRY.items()
            },
        }

    def gate_view(self) -> dict[str, Any]:
        return {
            "tools": {name: model.model_json_schema() for name, model in TOOL_PARAM_MODELS.items()},
            "fields": tuple(sorted(self.fields)),
            "table_groups": tuple(sorted(self.table_groups)),
            "operators": FILTER_OPERATORS,
            "text_fields": self.fields_allowed_for_tool("text_field_search"),
            "effect_fields": tuple(sorted(EFFECT_FIELDS)),
        }

    def supports(self, concept: str, table_group: str) -> bool:
        spec = self.fields.get(concept)
        return bool(spec and set(spec.columns_by_table) & set(self.table_groups.get(table_group, ())))

    def fields_allowed_for_tool(self, tool: str) -> tuple[str, ...]:
        allowed_roles = set(TOOL_SPEC_REGISTRY.allowed_roles(tool))
        return tuple(
            name
            for name, spec in sorted(self.fields.items())
            if not allowed_roles or allowed_roles.intersection(spec.roles)
        )

    def execution_tables(self, concepts: set[str], table_group: str) -> tuple[str, ...]:
        return tuple(
            table for table in self.table_groups.get(table_group, ())
            if all(table in self.fields[concept].columns_by_table for concept in concepts)
        )

    def text_execution_tables(
        self,
        search_concepts: set[str],
        required_concepts: set[str],
        table_group: str,
    ) -> tuple[str, ...]:
        return tuple(
            table for table in self.table_groups.get(table_group, ())
            if all(table in self.fields[concept].columns_by_table for concept in required_concepts)
            and any(table in self.fields[concept].columns_by_table for concept in search_concepts)
        )

    def column(self, concept: str, table: str) -> str:
        return self.fields[concept].columns_by_table[table]

    def table_group_aliases(self) -> dict[str, str]:
        aliases = {self._norm(name): name for name in self.table_groups}
        aliases.update({
            self._norm(alias): group
            for alias, group in TABLE_GROUP_ALIASES.items()
            if group in self.table_groups
        })
        return aliases

    def field_aliases(self) -> dict[str, str]:
        aliases: dict[str, str] = {}
        for name, spec in self.fields.items():
            variants = {
                name,
                name.replace("_", " "),
                name.replace("_", "-"),
                name.replace("_", ""),
                *spec.aliases,
            }
            for variant in variants:
                aliases[self._norm(variant)] = name
        return aliases

    def field_mentions(self, text: str) -> list[dict[str, Any]]:
        """Return deterministic, longest non-overlapping field mentions."""
        rendered = str(text or "")
        candidates: list[dict[str, Any]] = []
        seen: set[tuple[int, int, str]] = set()
        for concept, spec in self.fields.items():
            variants = tuple(dict.fromkeys(spec.mention_aliases))
            for alias in variants:
                tokens = re.findall(r"[A-Za-z0-9]+", str(alias))
                if not tokens:
                    continue
                pattern = (
                    r"(?<![A-Za-z0-9])"
                    + r"[\W_]+".join(re.escape(token) for token in tokens)
                    + r"(?![A-Za-z0-9])"
                )
                for match in re.finditer(pattern, rendered, flags=re.IGNORECASE):
                    key = (match.start(), match.end(), concept)
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append({
                        "surface": match.group(0),
                        "field_concept": concept,
                        "start": match.start(),
                        "end": match.end(),
                    })
        selected: list[dict[str, Any]] = []
        for candidate in sorted(
            candidates,
            key=lambda item: (-(item["end"] - item["start"]), item["start"], item["field_concept"]),
        ):
            if any(
                candidate["start"] < current["end"] and current["start"] < candidate["end"]
                for current in selected
            ):
                continue
            selected.append(candidate)
        result = []
        for index, item in enumerate(
            sorted(selected, key=lambda value: (value["start"], value["end"], value["field_concept"])),
            start=1,
        ):
            result.append({"id": f"fm{index}", **item})
        return result

    def fields_for_domains(
        self,
        domains: tuple[str, ...],
        *,
        capability: str,
        table_group: str = "all_rnai_tables",
    ) -> tuple[str, ...]:
        requested = set(domains)
        source_set_fields = {
            field
            for domain in requested
            for field in SEMANTIC_SOURCE_SETS.get(domain, {}).get(capability, ())
        }
        return tuple(
            spec.concept
            for spec in sorted(self.fields.values(), key=lambda item: item.concept)
            if (
                (
                    requested.intersection(spec.semantic_domains)
                    and (
                        capability in spec.semantic_capabilities
                        or (capability == "projection" and spec.default_projection)
                    )
                )
                or spec.concept in source_set_fields
            )
            and self.supports(spec.concept, table_group)
        )

    def table_group_mentions(self, text: str) -> list[dict[str, str]]:
        rendered = str(text or "")
        normalized = self._norm(rendered)
        table_groups: dict[str, dict[str, str]] = {}
        for alias, group in TABLE_GROUP_ALIASES.items():
            if group not in self.table_groups:
                continue
            alias_norm = self._norm(alias)
            if not alias_norm or alias_norm not in normalized:
                continue
            surface = self._matched_surface(rendered, alias)
            current = table_groups.get(group)
            if current is None or len(surface) > len(current["surface"]):
                table_groups[group] = {
                    "surface": surface,
                    "value": group,
                    "confidence": "high",
                }
        return list(table_groups.values())[:4]

    def literal_value_hints(self, text: str) -> list[dict[str, Any]]:
        rendered = str(text or "")
        if not EVIDENCE_ACTION_RE.search(rendered):
            return []
        hints: list[dict[str, Any]] = []
        if "target_pest" in self.fields:
            for match in LATIN_BINOMIAL_RE.finditer(rendered):
                if match.group(1).split()[0].lower() in LATIN_BINOMIAL_STOPWORDS:
                    continue
                hints.append({
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": match.group(1),
                    "confidence": "medium",
                    "reason": "looks_like_latin_binomial_entity_literal",
                })
        return hints[:4]

    @staticmethod
    def _norm(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())

    @staticmethod
    def _matched_surface(text: str, alias: str) -> str:
        pattern = re.compile(re.escape(alias).replace(r"\ ", r"\s+"), re.IGNORECASE)
        match = pattern.search(text)
        return match.group(0) if match else alias

    def assert_planner_view_is_opaque(self):
        rendered = json.dumps(self.planner_compact_view(), ensure_ascii=False)
        forbidden = set(self.table_columns)
        forbidden.update(column for columns in self.table_columns.values() for column in columns)
        leaked = sorted(value for value in forbidden if value and value in rendered)
        if leaked:
            raise ValueError(f"planner view leaks physical schema: {leaked[:5]}")
