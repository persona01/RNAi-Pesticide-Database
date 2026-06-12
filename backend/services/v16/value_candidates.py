from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from services.ai_indexes.entity_index import EntityIndex
from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes.value_index import ValueIndex

from .catalog import V16EvidenceCatalog


@dataclass(frozen=True)
class ValueCandidate:
    value: str
    confidence: float
    source: str
    matched_alias: str
    field_concept: str
    supporting_count: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "confidence": round(self.confidence, 4),
            "source": self.source,
            "matched_alias": self.matched_alias,
            "field_concept": self.field_concept,
            "count": self.supporting_count,
        }


@dataclass(frozen=True)
class CandidateSet:
    field_concept: str
    query: str
    candidates: tuple[ValueCandidate, ...]


class ValueCandidateProvider:
    def __init__(self, catalog: V16EvidenceCatalog, query: Callable):
        self.catalog = catalog
        self.query = query
        self._entity_index = None
        self._gene_index = None
        self._value_index = None

    def search(self, field_concept: str, query: str, scope, tables, limit: int) -> CandidateSet:
        candidates = [
            *self._database_candidates(field_concept, query, scope, tables, limit),
            *self._index_candidates(field_concept, query, limit),
        ]
        merged: dict[str, ValueCandidate] = {}
        for candidate in candidates:
            previous = merged.get(candidate.value)
            if previous is None:
                merged[candidate.value] = candidate
                continue
            sources = tuple(dict.fromkeys((*previous.source.split("+"), *candidate.source.split("+"))))
            merged[candidate.value] = ValueCandidate(
                candidate.value,
                max(previous.confidence, candidate.confidence),
                "+".join(sources),
                previous.matched_alias or candidate.matched_alias,
                field_concept,
                previous.supporting_count + candidate.supporting_count,
            )
        ranked = sorted(
            merged.values(),
            key=lambda item: (-item.confidence, -item.supporting_count, item.value),
        )
        return CandidateSet(field_concept, query, tuple(ranked[:limit]))

    def _database_candidates(self, field_concept, query, scope, tables, limit):
        result = []
        for table in tables:
            column = self.catalog.column(field_concept, table)
            clauses = [f'"{column}" IS NOT NULL', f'CAST("{column}" AS TEXT) ILIKE ?']
            values: list[Any] = [f"%{query}%"]
            operators = {"eq": "=", "ne": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}
            for item in scope:
                scope_column = self.catalog.column(item.field_concept, table)
                if item.operator == "in":
                    incoming = list(item.value if isinstance(item.value, list) else [item.value])
                    clauses.append(f'"{scope_column}" IN ({", ".join("?" for _ in incoming)})')
                    values.extend(incoming)
                else:
                    clauses.append(f'"{scope_column}" {operators[item.operator]} ?')
                    values.append(item.value)
            values.append(limit)
            rows = self.query(
                f'SELECT "{column}" AS value, COUNT(*) AS count FROM "{table}" '
                f'WHERE {" AND ".join(clauses)} '
                f'GROUP BY "{column}" ORDER BY count DESC LIMIT ?',
                tuple(values),
            )
            for row in rows:
                value = str(row["value"])
                left, right = query.strip().casefold(), value.strip().casefold()
                confidence = 1.0 if left == right else 0.82 if left in right or right in left else 0.6
                result.append(ValueCandidate(
                    value, confidence, "database_distinct_value", query, field_concept, int(row["count"])
                ))
        return result

    def _index_candidates(self, field_concept: str, query: str, limit: int):
        roles = set(self.catalog.fields[field_concept].roles)
        if "entity" in roles:
            self._entity_index = self._entity_index or EntityIndex()
            return [
                ValueCandidate(
                    str(item["canonical_name"]), float(item["score"]), "entity_index",
                    str(item.get("matched_alias") or ""), field_concept,
                )
                for item in self._entity_index.search(query, top_k=limit)
            ]
        if "gene" in roles:
            self._gene_index = self._gene_index or GeneIndex()
            return [
                ValueCandidate(
                    str(item["canonical_name"]), float(item["score"]), "gene_index",
                    str(item.get("matched_alias") or ""), field_concept,
                )
                for item in self._gene_index.search(query, top_k=limit)
            ]
        self._value_index = self._value_index or ValueIndex()
        physical_names = {
            value.casefold()
            for value in self.catalog.fields[field_concept].columns_by_table.values()
        }
        return [
            ValueCandidate(
                str(item["canonical_value"]), float(item["score"]), "value_index",
                str(item.get("matched_alias") or ""), field_concept,
            )
            for item in self._value_index.search(query, top_k=limit)
            if str(item.get("column") or "").casefold() in physical_names
        ]
