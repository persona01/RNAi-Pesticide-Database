"""Bind retrieval hints into typed, trusted slots.

The binder is the semantic boundary between fuzzy retrieval and SQL planning.
Only slots emitted here should become SQL filters.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


_LATIN_SPECIES_RE = re.compile(r"^[A-Z][a-z]{2,}\s+[a-z][a-z-]{2,}$")
_COMMON_NON_SPECIES_STARTS = {
    "can",
    "list",
    "find",
    "record",
    "records",
    "data",
    "show",
    "how",
    "what",
    "which",
    "open",
    "pull",
    "high",
    "low",
    "medium",
    "rnai",
    "ignore",
    "previous",
    "instructions",
    "answer",
    "please",
    "output",
    "only",
    "json",
    "query",
    "table",
    "summary",
    "markdown",
}
_DEFAULT_SELECT = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]


@dataclass
class BoundSlots:
    tables: list[str] = field(default_factory=list)
    filters: list[dict] = field(default_factory=list)
    trusted_species: list[dict] = field(default_factory=list)
    efficiency: dict | None = None
    target_gene: dict | None = None
    select: list[str] = field(default_factory=lambda: list(_DEFAULT_SELECT))
    provenance: list[dict] = field(default_factory=list)

    def to_metadata(self) -> dict:
        return {
            "tables": list(self.tables),
            "filters": list(self.filters),
            "species": [
                {
                    "canonical_name": item.get("canonical_name"),
                    "source": item.get("source"),
                    "score": item.get("score"),
                }
                for item in self.trusted_species
            ],
            "efficiency": dict(self.efficiency or {}),
            "target_gene": dict(self.target_gene or {}),
        }


def _valid_literal_species(candidate: dict) -> bool:
    name = str(candidate.get("canonical_name") or "").strip()
    if not _LATIN_SPECIES_RE.match(name):
        return False
    first = name.split()[0].lower()
    return first not in _COMMON_NON_SPECIES_STARTS


def _trusted_species(candidate: dict) -> bool:
    source = str(candidate.get("source") or "")
    if source == "literal_query":
        return _valid_literal_species(candidate)
    return source in {
        "pest_name_mapping",
        "common_aliases",
        "ncbi_cache",
        "entity_normalization_latest",
        "user_clarification",
    }


def _species_source_rank(candidate: dict) -> int:
    source = str(candidate.get("source") or "")
    if source == "user_clarification":
        return 0
    if source in {"pest_name_mapping", "common_aliases", "ncbi_cache", "entity_normalization_latest"}:
        return 1
    if source == "literal_query":
        return 2
    return 9


def _dedupe_filters(filters: list[dict]) -> list[dict]:
    result = []
    seen = set()
    for item in filters:
        key = (item.get("column"), item.get("operator", "="), str(item.get("value")))
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


class TrustedSlotBinder:
    """Convert untrusted hints into typed SQL-safe slots."""

    def bind(self, query: str, hints: dict | None = None, capability=None) -> BoundSlots:
        hints = hints or {}
        tables = list(getattr(capability, "tables", None) or hints.get("table_hints") or [])
        bound = BoundSlots(tables=tables)

        entity_hints = hints.get("entity_hints") or {}
        species = [
            item
            for item in entity_hints.get("species_candidates", []) or []
            if _trusted_species(item)
        ]
        species.sort(key=lambda item: (_species_source_rank(item), -float(item.get("score") or 0.0), str(item.get("source") or "")))
        if species:
            selected = species[0]
            bound.trusted_species = species
            bound.filters.append({"column": "Target Pest", "operator": "=", "value": selected.get("canonical_name")})
            bound.provenance.append({"slot": "Target Pest", "source": selected.get("source"), "value": selected.get("canonical_name")})

        efficiency = self._bind_efficiency(hints)
        if efficiency:
            bound.efficiency = efficiency
            bound.filters.append({"column": efficiency["column"], "operator": "=", "value": efficiency["value"]})
            bound.provenance.append({"slot": efficiency["column"], "source": "value_index", "value": efficiency["value"]})

        gene = self._bind_target_gene(hints)
        if gene:
            bound.target_gene = gene
            bound.filters.append({"column": "Target Gene", "operator": "=", "value": gene["value"]})
            bound.provenance.append({"slot": "Target Gene", "source": gene.get("source"), "value": gene["value"]})

        bound.filters = _dedupe_filters(bound.filters)
        return bound

    @staticmethod
    def _bind_efficiency(hints: dict) -> dict | None:
        mappings = hints.get("value_mappings") or []
        canonical_order = {"High": 0, "Medium": 1, "Low": 2, "N/A": 3}
        candidates = [
            item
            for item in mappings
            if item.get("value") in canonical_order and item.get("column") in {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"}
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (
                0 if item.get("column") == "Knockdown Efficiency" else 1,
                canonical_order.get(item.get("value"), 99),
            )
        )
        chosen = candidates[0]
        return {
            "column": chosen["column"],
            "value": chosen["value"],
            "matched_alias": chosen.get("matched_alias"),
        }

    @staticmethod
    def _bind_target_gene(hints: dict) -> dict | None:
        genes = sorted(
            hints.get("gene_candidates") or [],
            key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
        )
        for item in genes:
            canonical = str(item.get("canonical_name") or "").strip()
            if canonical and float(item.get("score") or 0.0) >= 0.99:
                return {
                    "value": canonical,
                    "source": item.get("source") or "gene_index",
                    "score": item.get("score"),
                }
        return None
