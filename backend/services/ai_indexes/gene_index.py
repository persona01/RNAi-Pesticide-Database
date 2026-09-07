from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path

from ._common import normalize_text, unique_sorted, _word_boundary_in
from .gene_filters import should_exclude_gene_record

log = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
_CACHE_PATH = _ROOT / "ai_indexes_cache" / "gene_index_cache.json"
_STALE_DAYS = 30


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
        self._records_by_canonical: dict[str, GeneRecord] = {}
        self._exact_lookup: dict[str, list[GeneRecord]] = {}
        self._cache_timestamp: str | None = None
        self._build()
        self._rebuild_exact_lookup()

    def _rebuild_exact_lookup(self):
        lookup: dict[str, list[GeneRecord]] = {}
        for record in self.records:
            for term in record.all_terms():
                normalized = normalize_text(term)
                if normalized:
                    lookup.setdefault(normalized, []).append(record)
        self._exact_lookup = lookup

    def exact_search(self, query: str, top_k: int = 8) -> list[dict]:
        """Return only complete canonical-name/alias matches in constant time."""
        query_norm = normalize_text(query)
        records = self._exact_lookup.get(query_norm, []) if query_norm else []
        return [
            {
                "entity_type": "gene",
                "canonical_name": record.canonical_name,
                "aliases": list(record.aliases),
                "table_scope": list(record.table_scope),
                "score": 1.0,
                "matched_alias": next(
                    (term for term in record.all_terms() if normalize_text(term) == query_norm),
                    record.canonical_name,
                ),
            }
            for record in sorted(records, key=lambda item: item.canonical_name)[:top_k]
        ]

    def _add_record(self, record: GeneRecord):
        existing = self._records_by_canonical.get(record.canonical_name)
        if existing:
            existing.aliases = unique_sorted([*existing.aliases, *record.aliases])
            existing.table_scope = unique_sorted([*existing.table_scope, *record.table_scope])
            return
        self.records.append(record)
        self._records_by_canonical[record.canonical_name] = record

    def _build(self):
        self._load_from_cache()

    def _load_from_cache(self):
        """Load gene records from pre-built cache JSON.

        Cache is produced by ``scripts/maintenance/build_ai_indexes.py``.
        On missing/corrupt file logs an error and leaves self.records empty.
        """
        if not _CACHE_PATH.exists():
            log.error("[GeneIndex] cache file not found: %s. Run build_ai_indexes.py first.", _CACHE_PATH)
            return
        try:
            data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            log.error("[GeneIndex] failed to parse cache file %s: %s", _CACHE_PATH, exc)
            return

        if not isinstance(data, dict) or not isinstance(data.get("records"), list):
            log.error("[GeneIndex] invalid cache format in %s", _CACHE_PATH)
            return

        self._cache_timestamp = data.get("built_at")
        if self._cache_timestamp:
            try:
                built_dt = datetime.fromisoformat(self._cache_timestamp.replace("Z", "+00:00"))
                age = datetime.now(timezone.utc) - built_dt
                if age > timedelta(days=_STALE_DAYS):
                    log.warning("[GeneIndex] cache is %d days old (built_at=%s). Consider re-running build_ai_indexes.py.",
                                age.days, self._cache_timestamp)
            except Exception:
                pass

        loaded = 0
        for entry in data["records"]:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("canonical_name") or "").strip()
            if not name:
                continue
            if should_exclude_gene_record(name):
                continue
            try:
                self._add_record(GeneRecord(
                    canonical_name=name,
                    aliases=list(entry.get("aliases") or [name]),
                    table_scope=list(entry.get("table_scope") or []),
                ))
                loaded += 1
            except Exception as exc:
                log.warning("[GeneIndex] skipping corrupt record %r: %s", name, exc)

        log.info("[GeneIndex] loaded %d records from cache (built_at=%s)", loaded, self._cache_timestamp)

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
