from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from config import VALID_TABLES
from schema_service import _SEARCH_COLUMN_TEMPLATES, get_table_columns

from ._common import jaccard_score, normalize_text, tokenize, unique_sorted


_ROOT = Path(__file__).resolve().parents[2]
_REGISTRY_PATH = _ROOT / "config" / "schema_registry.json"


def _slugify_column(name: str) -> str:
    return normalize_text(name).replace(" ", "")


def _alias_variants(name: str) -> list[str]:
    base = str(name or "").strip()
    normalized = normalize_text(base)
    variants = {
        base,
        normalized,
        normalized.replace(" ", ""),
        base.lower(),
        base.replace("  ", " "),
    }
    cleaned = normalized.replace(" ", "")
    if cleaned == "transgenicsite":
        variants.update({"transgenic site", "transgenic  site"})
    if cleaned in {"genbankaccession", "accession"}:
        variants.update({"genbank accession", "genbank", "accession"})
    if cleaned in {"rnapestcidesequence", "rnapsequence", "rnapesticidesequence"}:
        variants.update({"rna pesticide sequence", "rna sequence", "sequence"})
    if cleaned in {"targetmrnasequence", "mrnasequence"}:
        variants.update({"target mrna sequence", "mrna sequence"})
    if cleaned == "applicationmethod":
        variants.update({"application method", "application"})
    if cleaned == "deliverymaterial":
        variants.update({"delivery material", "delivery"})
    if cleaned == "feedingmaterial":
        variants.update({"feeding material", "feeding"})
    if cleaned == "transformationmethod":
        variants.update({"transformation method", "transformation"})
    if cleaned == "knockdownefficiency":
        variants.update(
            {
                "knockdown efficiency",
                "silencing efficiency",
                "knockdown effect",
                "high efficiency",
                "efficiency",
            }
        )
    if cleaned == "rnaiefficiencyonphenotype":
        variants.update(
            {
                "rnai efficiency on phenotype",
                "phenotype efficiency",
                "phenotypic efficiency",
            }
        )
    return unique_sorted(v for v in variants if v)


@dataclass
class SchemaField:
    table: str
    column: str
    data_type: str | None = None
    enums: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    query_roles: list[str] = field(default_factory=list)

    @property
    def normalized_column(self) -> str:
        return _slugify_column(self.column)


class SchemaIndex:
    def __init__(self, registry_path: Path | None = None):
        self.registry_path = registry_path or _REGISTRY_PATH
        self.registry = self._load_registry()
        self.table_columns = self._load_table_columns()
        self.fields: list[SchemaField] = []
        self._field_lookup: dict[tuple[str, str], SchemaField] = {}
        self._alias_lookup: dict[str, list[SchemaField]] = {}
        self._build()

    def _field_allowed_in_table(self, field: SchemaField, table: str | None) -> bool:
        if table in (None, "*"):
            return True
        if field.table == table:
            return True
        if field.table != "*":
            return False
        return field.column in set(self.table_columns.get(table, []))

    def _load_registry(self) -> dict:
        if not self.registry_path.exists():
            return {"base_fields": {}, "specific_fields": {}}
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def _load_table_columns(self) -> dict[str, list[str]]:
        try:
            table_columns = get_table_columns()
            if isinstance(table_columns, dict) and table_columns:
                return table_columns
        except Exception:
            pass

        template_columns: dict[str, list[str]] = {}
        try:
            for table, columns in _SEARCH_COLUMN_TEMPLATES.items():
                template_columns[table] = unique_sorted([str(column.get("key", "")).strip() for column in columns if str(column.get("key", "")).strip()])
            if template_columns:
                return template_columns
        except Exception:
            pass

        table_columns: dict[str, list[str]] = {table: [] for table in VALID_TABLES}
        for field_name, meta in self.registry.get("base_fields", {}).items():
            column = meta.get("db_column", field_name)
            for table in VALID_TABLES:
                table_columns.setdefault(table, []).append(column)
        for table, fields in self.registry.get("specific_fields", {}).items():
            for field_name, meta in fields.items():
                column = meta.get("db_column", field_name)
                table_columns.setdefault(table, []).append(column)
        for table, columns in list(table_columns.items()):
            table_columns[table] = unique_sorted(columns)
        return table_columns

    def _add_field(self, field: SchemaField):
        key = (field.table, field.column)
        if key in self._field_lookup:
            return
        self._field_lookup[key] = field
        self.fields.append(field)
        aliases = unique_sorted([field.column, *field.aliases, _slugify_column(field.column)])
        for alias in aliases:
            norm = normalize_text(alias)
            if not norm:
                continue
            self._alias_lookup.setdefault(norm, []).append(field)

    def _build(self):
        base_fields = self.registry.get("base_fields", {})
        specific_fields = self.registry.get("specific_fields", {})

        for field_name, meta in base_fields.items():
            column = meta.get("db_column", field_name)
            data_type = meta.get("type")
            enums = list(meta.get("enums") or [])
            aliases = _alias_variants(column)
            aliases.extend(_alias_variants(field_name))
            roles = ["filter", "group_by", "display"]
            if data_type == "integer":
                roles.append("aggregate")
            self._add_field(
                SchemaField(
                    table="*",
                    column=column,
                    data_type=data_type,
                    enums=enums,
                    aliases=unique_sorted(aliases),
                    query_roles=unique_sorted(roles),
                )
            )

        for table, fields in specific_fields.items():
            for field_name, meta in fields.items():
                column = meta.get("db_column", field_name)
                data_type = meta.get("type")
                enums = list(meta.get("enums") or [])
                aliases = _alias_variants(column)
                aliases.extend(_alias_variants(field_name))
                roles = ["filter", "group_by", "display"]
                if data_type == "integer":
                    roles.append("aggregate")
                self._add_field(
                    SchemaField(
                        table=table,
                        column=column,
                        data_type=data_type,
                        enums=enums,
                        aliases=unique_sorted(aliases),
                        query_roles=unique_sorted(roles),
                    )
                )

        for table, columns in self.table_columns.items():
            existing = {field.column for field in self.fields if field.table in ("*", table)}
            for column in columns:
                if column in existing:
                    continue
                self._add_field(
                    SchemaField(
                        table=table,
                        column=column,
                        aliases=_alias_variants(column),
                        query_roles=["filter", "display"],
                    )
                )

    def all_tables(self) -> list[str]:
        return list(VALID_TABLES)

    def columns_for_table(self, table: str) -> list[str]:
        return list(self.table_columns.get(table, []))

    def fields_for_table(self, table: str) -> list[SchemaField]:
        return [field for field in self.fields if self._field_allowed_in_table(field, table)]

    def resolve_column(self, name: str, table: str | None = None) -> str | None:
        if not name:
            return None
        query_norm = normalize_text(name)
        if not query_norm:
            return None

        known_norms = set()
        for field in self.fields:
            known_norms.add(normalize_text(field.column))
            known_norms.update(normalize_text(alias) for alias in field.aliases if alias)

        direct_matches = []
        for field in self.fields:
            if not self._field_allowed_in_table(field, table):
                continue
            if query_norm == normalize_text(field.column):
                direct_matches.append(field)
                continue
            if query_norm == field.normalized_column:
                direct_matches.append(field)
                continue
            if query_norm in {normalize_text(alias) for alias in field.aliases}:
                direct_matches.append(field)
                continue

        if direct_matches:
            if table:
                scoped_specific = [field for field in direct_matches if field.table == table]
                if scoped_specific:
                    return scoped_specific[0].column
                scoped_wildcard = [field for field in direct_matches if field.table == "*"]
                if scoped_wildcard:
                    return scoped_wildcard[0].column
            return direct_matches[0].column

        if table not in (None, "*") and query_norm in known_norms:
            return None

        candidates = self.search(name, table=table, top_k=1)
        return candidates[0]["column"] if candidates else None

    def get_field(self, column: str, table: str | None = None) -> SchemaField | None:
        if table:
            field = self._field_lookup.get((table, column))
            if field:
                return field
        wildcard = self._field_lookup.get(("*", column))
        if wildcard and self._field_allowed_in_table(wildcard, table):
            return wildcard
        for field in self.fields:
            if field.column == column and self._field_allowed_in_table(field, table):
                return field
        return None

    def search(self, query: str, table: str | None = None, top_k: int = 8) -> list[dict]:
        query_norm = normalize_text(query)
        query_tokens = set(tokenize(query))
        if not query_norm:
            return []

        known_norms = set()
        for field in self.fields:
            known_norms.add(normalize_text(field.column))
            known_norms.update(normalize_text(alias) for alias in field.aliases if alias)
        if table not in (None, "*") and query_norm in known_norms:
            exact_scoped_match = any(
                field.column and normalize_text(field.column) == query_norm and self._field_allowed_in_table(field, table)
                for field in self.fields
            )
            if not exact_scoped_match:
                return []

        scored = []
        for field in self.fields:
            if not self._field_allowed_in_table(field, table):
                continue

            alias_norms = [normalize_text(alias) for alias in field.aliases if alias]
            alias_norms = [alias for alias in alias_norms if alias]
            score = 0.0
            matched_alias = None

            if query_norm == normalize_text(field.column):
                score = 1.0
                matched_alias = field.column
            else:
                for alias in alias_norms:
                    if not alias:
                        continue
                    if query_norm == alias:
                        score = max(score, 0.99)
                        matched_alias = alias
                    elif alias in query_norm or query_norm in alias:
                        bonus = min(len(alias), len(query_norm)) / max(len(alias), len(query_norm))
                        score = max(score, 0.92 + bonus * 0.05)
                        matched_alias = alias

                token_overlap = jaccard_score(query_tokens, set(tokenize(" ".join(alias_norms) or field.column)))
                score = max(score, 0.55 + token_overlap * 0.4)

            if score > 0.0:
                if table and field.table == table:
                    score += 0.03
                scored.append(
                    {
                        "table": field.table,
                        "column": field.column,
                        "data_type": field.data_type,
                        "enums": list(field.enums),
                        "aliases": list(field.aliases),
                        "query_roles": list(field.query_roles),
                        "score": round(min(score, 1.0), 4),
                        "matched_alias": matched_alias,
                    }
                )

        scored.sort(key=lambda item: (-item["score"], item["column"], item["table"]))
        return scored[:top_k]
