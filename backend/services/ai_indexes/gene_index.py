from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from ._common import normalize_text, unique_sorted, _word_boundary_in, _word_boundary_in, _word_boundary_in, _word_boundary_in


_ROOT = Path(__file__).resolve().parents[2]
_DATA_DIR = _ROOT / "outer_reference" / "data"
_TARGET_GENE_COLUMNS = {"targetgene", "target gene"}


@dataclass
class GeneRecord:
    canonical_name: str
    aliases: list[str] = field(default_factory=list)
    table_scope: list[str] = field(default_factory=list)

    def all_terms(self) -> list[str]:
        return unique_sorted([self.canonical_name, *self.aliases])


class GeneIndex:
    def __init__(self):
        self.records: list[GeneRecord] = []
        self._build()

    def _add_record(self, record: GeneRecord):
        existing = next((item for item in self.records if item.canonical_name == record.canonical_name), None)
        if existing:
            existing.aliases = unique_sorted([*existing.aliases, *record.aliases])
            existing.table_scope = unique_sorted([*existing.table_scope, *record.table_scope])
            return
        self.records.append(record)

    @staticmethod
    def _match_columns(fieldnames: list[str] | None) -> list[str]:
        matches = []
        for field in fieldnames or []:
            if normalize_text(field).replace(" ", "") in _TARGET_GENE_COLUMNS:
                matches.append(field)
        return matches

    def _build(self):
        if not _DATA_DIR.exists():
            return
        for path in sorted(_DATA_DIR.glob("*.csv")):
            table = path.stem.lower()
            try:
                with path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
                    reader = csv.DictReader(f)
                    target_columns = self._match_columns(reader.fieldnames)
                    if not target_columns:
                        continue
                    for row in reader:
                        for column in target_columns:
                            raw = str(row.get(column) or "").strip()
                            if not raw:
                                continue
                            self._add_record(
                                GeneRecord(
                                    canonical_name=raw,
                                    aliases=[raw],
                                    table_scope=[table],
                                )
                            )
            except Exception:
                continue

    def search(self, query: str, top_k: int = 8) -> list[dict]:
        query_norm = normalize_text(query)
        if not query_norm:
            return []

        scored = []
        for record in self.records:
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
                if len(alias_norm) >= 3 and _word_boundary_in(alias_norm, query_norm):
                    score = 0.94 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.04
                    if score > best_score:
                        best_score = score
                        best_alias = alias
                    continue
            if best_score > 0.0:
                scored.append(
                    {
                        "entity_type": "gene",
                        "canonical_name": record.canonical_name,
                        "aliases": list(record.aliases),
                        "table_scope": list(record.table_scope),
                        "score": round(min(best_score, 1.0), 4),
                        "matched_alias": best_alias,
                    }
                )

        scored.sort(key=lambda item: (-item["score"], item["canonical_name"]))
        return scored[:top_k]
