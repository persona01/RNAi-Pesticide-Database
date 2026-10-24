from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path

from ._common import normalize_text, tokenize, unique_sorted, _word_boundary_in
from .entity_record_lookup import EntityRecordLookup, index_fingerprint

log = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[2]
_CACHE_PATH = _ROOT / "ai_indexes_cache" / "entity_index_cache.json"
_RECORD_LOOKUP_PATH = _ROOT / "ai_indexes_cache" / "entity_record_lookup_cache.json"
_STALE_DAYS = 30

# Order aliases moved to backend/config/pest_order_aliases.json when
# extract_hints() (their only consumer) was removed. Literal-species extraction
# was removed in the same change; its stop-word sets are gone with it.


@dataclass
class EntityRecord:
    canonical_name: str
    entity_type: str = "species"
    aliases: list[str] = field(default_factory=list)
    taxonomy_id: str | None = None
    source: str = "db_extract"
    table_scope: list[str] = field(default_factory=list)

    def all_terms(self) -> list[str]:
        return unique_sorted([self.canonical_name, *self.aliases])


class EntityIndex:
    def __init__(self):
        self.records: list[EntityRecord] = []
        self.record_lookup: EntityRecordLookup | None = None
        self._cache_timestamp: str | None = None
        self._cache_fingerprint: str | None = None
        self._normalization_available: bool = False
        self._build()
        self._load_record_lookup()

    def _add_record(self, record: EntityRecord):
        existing = next(
            (item for item in self.records if item.canonical_name == record.canonical_name and item.entity_type == record.entity_type),
            None,
        )
        if existing:
            existing.aliases = unique_sorted([*existing.aliases, *record.aliases])
            if not existing.taxonomy_id:
                existing.taxonomy_id = record.taxonomy_id
            existing.source = existing.source or record.source
            return
        self.records.append(record)

    def _build(self):
        self._load_from_cache()

    def _load_from_cache(self):
        """Load entity records from pre-built cache JSON.

        Cache is produced by ``scripts/maintenance/build_ai_indexes.py`` and already
        contains merged data from PostgreSQL, species_alias_cache.json,
        and entity_normalization_latest.
        """
        if not _CACHE_PATH.exists():
            log.error("[EntityIndex] cache file not found: %s. Run build_ai_indexes.py first.", _CACHE_PATH)
            return
        try:
            data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            log.error("[EntityIndex] failed to parse cache file %s: %s", _CACHE_PATH, exc)
            return

        if not isinstance(data, dict) or not isinstance(data.get("records"), list):
            log.error("[EntityIndex] invalid cache format in %s", _CACHE_PATH)
            return

        self._cache_timestamp = data.get("built_at")
        self._cache_fingerprint = index_fingerprint(data)
        self._normalization_available = bool(data.get("normalization_available"))

        if self._cache_timestamp:
            try:
                built_dt = datetime.fromisoformat(self._cache_timestamp.replace("Z", "+00:00"))
                age = datetime.now(timezone.utc) - built_dt
                if age > timedelta(days=_STALE_DAYS):
                    log.warning("[EntityIndex] cache is %d days old (built_at=%s). Consider re-running build_ai_indexes.py.",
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
            try:
                self._add_record(EntityRecord(
                    canonical_name=name,
                    entity_type=str(entry.get("entity_type") or "species"),
                    aliases=list(entry.get("aliases") or [name]),
                    taxonomy_id=entry.get("taxonomy_id"),
                    source=str(entry.get("source") or "cache"),
                    table_scope=list(entry.get("table_scope") or []),
                ))
                loaded += 1
            except Exception as exc:
                log.warning("[EntityIndex] skipping corrupt record %r: %s", name, exc)

        log.info("[EntityIndex] loaded %d records from cache (built_at=%s, normalization=%s)",
                 loaded, self._cache_timestamp, self._normalization_available)

    def _load_record_lookup(self):
        if not _RECORD_LOOKUP_PATH.exists():
            return
        try:
            payload = json.loads(_RECORD_LOOKUP_PATH.read_text(encoding="utf-8"))
            if (payload.get("entity_index_built_at") != self._cache_timestamp
                    or payload.get("entity_index_fingerprint") != self._cache_fingerprint):
                log.warning("[EntityIndex] record lookup was built from a different entity index")
                return
            self.record_lookup = EntityRecordLookup(payload, [record.__dict__ for record in self.records])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("[EntityIndex] record lookup unavailable: %s", exc)

    def lookup_database_records(self, value: str, *, entity_type: str = "species") -> list[dict]:
        """Return exact-alias database rows; ambiguous aliases match raw text only."""
        if self.record_lookup is None:
            return []
        return self.record_lookup.records_for(value, entity_type=entity_type)

    # ------------------------------------------------------------------
    # Matching
    # ------------------------------------------------------------------

    @staticmethod
    def _score(query_norm: str, record: EntityRecord) -> tuple[float, str | None]:
        best_score = 0.0
        best_alias = None
        query_tokens = set(tokenize(query_norm))
        for alias in record.all_terms():
            alias_norm = normalize_text(alias)
            if not alias_norm:
                continue
            if alias_norm == query_norm:
                return 1.0, alias
            if _word_boundary_in(alias_norm, query_norm):
                score = 0.92 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.06
                if score > best_score:
                    best_score = score
                    best_alias = alias
                continue
            alias_tokens = set(tokenize(alias_norm))
            if not alias_tokens:
                continue
            jaccard = len(query_tokens & alias_tokens) / len(query_tokens | alias_tokens) if query_tokens | alias_tokens else 0.0
            ratio = SequenceMatcher(None, query_norm, alias_norm).ratio()
            score = max(jaccard * 0.7 + ratio * 0.3, ratio * 0.85)
            if score > best_score:
                best_score = score
                best_alias = alias
        return best_score, best_alias

    def search(self, query: str, top_k: int = 8, entity_type: str | None = None) -> list[dict]:
        query_norm = normalize_text(query)
        if not query_norm:
            return []

        scored = []
        for record in self.records:
            if entity_type and record.entity_type != entity_type:
                continue
            score, matched_alias = self._score(query_norm, record)
            if score <= 0.45:
                continue
            scored.append(
                {
                    "entity_type": record.entity_type,
                    "canonical_name": record.canonical_name,
                    "aliases": list(record.aliases),
                    "taxonomy_id": record.taxonomy_id,
                    "source": record.source,
                    "table_scope": list(record.table_scope),
                    "score": round(min(score, 1.0), 4),
                    "matched_alias": matched_alias,
                }
            )

        scored.sort(key=lambda item: (-item["score"], item["canonical_name"]))
        return scored[:top_k]

    def resolve(self, query: str, entity_type: str | None = None) -> dict | None:
        candidates = self.search(query, top_k=1, entity_type=entity_type)
        return candidates[0] if candidates else None
