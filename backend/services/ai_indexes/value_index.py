from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ._common import normalize_text, tokenize, unique_sorted, _word_boundary_in, _word_boundary_in, _word_boundary_in, _word_boundary_in


_EFFICIENCY_FIELD_ALIASES = {
    "Knockdown Efficiency": [
        "high efficiency",
        "high-efficiency",
        "high knockdown",
        "strong knockdown",
        "strong silencing",
        "高效",
        "高效率",
        "高敲低效率",
    ],
    "RNAi Efficiency on Phenotype": [
        "high efficiency",
        "high-efficiency",
        "high",
        "高效",
        "高效率",
        "phenotype high",
        "high phenotype",
        "high phenotype effect",
    ],
}

_EFFICIENCY_VALUE_ALIASES = {
    "High": ["high", "best", "strong", "excellent", "高", "高效", "高效率", "high efficiency", "high-efficiency"],
    "Medium": ["medium", "moderate", "mid", "中", "中等"],
    "Low": ["low", "weak", "poor", "低", "低效"],
    "N/A": ["n/a", "na", "none", "unknown", "not available", "无", "未标注"],
}

_RNA_TYPE_ALIASES = {
    "dsRNA": ["dsrna", "double stranded rna", "double-stranded rna"],
    "siRNA": ["sirna", "small interfering rna", "small-interfering rna"],
    "hpRNA": ["hprna", "hairpin rna"],
    "miRNA": ["mirna", "micro rna", "micro-rna"],
}

_DEVELOPMENT_STAGE_ALIASES = {
    "Egg": ["egg", "卵", "卵期"],
    "Larva/Nymph": ["larva", "nymph", "larva/nymph", "幼虫", "若虫"],
    "Pupa": ["pupa", "蛹", "蛹期"],
    "Adult": ["adult", "成虫", "成虫期"],
}


@dataclass
class ValueRecord:
    column: str
    canonical_value: str
    aliases: list[str] = field(default_factory=list)
    table_scope: list[str] = field(default_factory=list)

    def all_terms(self) -> list[str]:
        return unique_sorted([self.canonical_value, *self.aliases])


class ValueIndex:
    def __init__(self, schema_index=None):
        self.schema_index = schema_index
        self.records: list[ValueRecord] = []
        self._build()

    def _add_record(self, record: ValueRecord):
        existing = next(
            (item for item in self.records if item.column == record.column and item.canonical_value == record.canonical_value),
            None,
        )
        if existing:
            existing.aliases = unique_sorted([*existing.aliases, *record.aliases])
            existing.table_scope = unique_sorted([*existing.table_scope, *record.table_scope])
            return
        self.records.append(record)

    def _build(self):
        for column, aliases in _EFFICIENCY_FIELD_ALIASES.items():
            for canonical, value_aliases in _EFFICIENCY_VALUE_ALIASES.items():
                canonical_aliases = list(value_aliases)
                if canonical == "High":
                    canonical_aliases.extend(aliases)
                self._add_record(
                    ValueRecord(
                        column=column,
                        canonical_value=canonical,
                        aliases=canonical_aliases,
                        table_scope=["sigs", "higs", "migs", "vigs", "others"],
                    )
                )

        for canonical, aliases in _RNA_TYPE_ALIASES.items():
            self._add_record(ValueRecord(column="RNA Type", canonical_value=canonical, aliases=aliases))

        for canonical, aliases in _DEVELOPMENT_STAGE_ALIASES.items():
            self._add_record(ValueRecord(column="Pest Developmental Stage", canonical_value=canonical, aliases=aliases))

    def resolve(self, column: str, value: str, table: str | None = None) -> dict | None:
        query_norm = normalize_text(value)
        if not query_norm:
            return None

        def _collect(records):
            candidates = []
            for record in records:
                if table and record.table_scope and table not in record.table_scope:
                    continue
                for alias in record.all_terms():
                    alias_norm = normalize_text(alias)
                    if not alias_norm:
                        continue
                    if query_norm == alias_norm or query_norm == normalize_text(record.canonical_value):
                        candidates.append((1.0, record, alias))
                        continue
                    if _word_boundary_in(alias_norm, query_norm):
                        score = 0.92 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.05
                        candidates.append((score, record, alias))
                        continue
                    query_tokens = set(tokenize(query_norm))
                    alias_tokens = set(tokenize(alias_norm))
                    if not query_tokens or not alias_tokens:
                        continue
                    overlap = len(query_tokens & alias_tokens) / len(query_tokens | alias_tokens)
                    if overlap >= 0.5:
                        candidates.append((0.65 + overlap * 0.3, record, alias))
            return candidates

        exact_records = [record for record in self.records if record.column == column]
        candidates = _collect(exact_records)
        if not candidates:
            candidates = _collect(self.records)
        if not candidates:
            return None

        candidates.sort(key=lambda item: (-item[0], item[1].canonical_value, item[1].column))
        score, record, alias = candidates[0]
        return {
            "column": record.column,
            "canonical_value": record.canonical_value,
            "aliases": list(record.aliases),
            "table_scope": list(record.table_scope),
            "score": round(min(score, 1.0), 4),
            "matched_alias": alias,
        }

    def search(self, query: str, table: str | None = None, top_k: int = 10) -> list[dict]:
        query_norm = normalize_text(query)
        if not query_norm:
            return []

        scored = []
        for record in self.records:
            if table and record.table_scope and table not in record.table_scope:
                continue
            best_score = 0.0
            best_alias = None
            for alias in record.all_terms():
                alias_norm = normalize_text(alias)
                if not alias_norm:
                    continue
                if query_norm == alias_norm:
                    best_score = 1.0
                    best_alias = alias
                    break
                if _word_boundary_in(alias_norm, query_norm):
                    score = 0.9 + (
                        min(len(alias_norm), len(query_norm))
                        / max(len(alias_norm), len(query_norm))
                    ) * 0.09
                    if score > best_score:
                        best_score = score
                        best_alias = alias
            if best_alias is not None:
                scored.append(
                    {
                        "column": record.column,
                        "canonical_value": record.canonical_value,
                        "aliases": list(record.aliases),
                        "table_scope": list(record.table_scope),
                        "score": round(best_score, 4),
                        "matched_alias": best_alias,
                    }
                )

        if any(item["score"] == 1.0 for item in scored):
            scored = [item for item in scored if item["score"] == 1.0]
        scored.sort(key=lambda item: (-item["score"], item["canonical_value"]))
        return scored[:top_k]
