"""Build static cache files for GeneIndex and EntityIndex.

Run this script whenever the database contents change (new genes, species, etc.)
to refresh the cached indexes used by the AI assistant at runtime.

Usage:
    cd backend
    python scripts/build_ai_indexes.py

Output:
    ai_indexes_cache/gene_index_cache.json
    ai_indexes_cache/entity_index_cache.json
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure backend/ is on sys.path so we can import database, config, etc.
_SCRIPT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _SCRIPT_DIR.parent
sys.path.insert(0, str(_BACKEND_DIR))

from config import VALID_TABLES  # noqa: E402
from database import get_db  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

_CACHE_DIR = _BACKEND_DIR / "ai_indexes_cache"
_ALIAS_CACHE_PATH = _BACKEND_DIR / "backend_operator" / "species_alias_cache.json"


# ── helpers ──────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_species_aliases() -> dict:
    """Load species_alias_cache.json (same logic as EntityIndex._load_alias_cache)."""
    if not _ALIAS_CACHE_PATH.exists():
        log.warning("[alias] species_alias_cache.json not found at %s", _ALIAS_CACHE_PATH)
        return {}
    try:
        data = json.loads(_ALIAS_CACHE_PATH.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        log.warning("[alias] failed to read species_alias_cache.json: %s", exc)
        return {}


def _unique_sorted(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = item.strip()
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    result.sort(key=str.lower)
    return result


# ── GeneIndex builder ────────────────────────────────────────────────────────

# Split on "and", ";" always; split on "," only when ALL parts look like gene names.
_AND_SEMI_RE = re.compile(r"\s*(?:;|\band\b)\s*", re.IGNORECASE)
_DNA_RE = re.compile(r"^[ATCGatcg\s]{20,}$")
_MAX_GENE_LEN = 80


def _looks_like_gene(name: str) -> bool:
    """Heuristic: a gene name is typically short (1-4 tokens), alphanumeric."""
    if not name or len(name) > _MAX_GENE_LEN:
        return False
    tokens = name.split()
    if len(tokens) > 4:
        return False
    # Reject if it looks like a DNA sequence
    if _DNA_RE.match(name):
        return False
    return True


def _split_gene_entry(raw: str) -> list[str]:
    """Split a raw Target Gene value into individual gene names."""
    text = raw.strip()
    if not text:
        return []
    # Multiline: split lines first, then recurse
    if "\n" in text:
        results = []
        for line in text.split("\n"):
            results.extend(_split_gene_entry(line))
        return results
    # Too long: likely a sequence or description, skip entirely
    if len(text) > _MAX_GENE_LEN:
        return []
    # For comma splits: only split if ALL resulting parts look like genes
    comma_parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(comma_parts) > 1 and all(_looks_like_gene(p) for p in comma_parts):
        # Recursively split each comma part (handles "a,b and c")
        results = []
        for p in comma_parts:
            results.extend(_split_gene_entry(p))
        return results
    # Split on "and" and ";"
    parts = _AND_SEMI_RE.split(text)
    return [p.strip() for p in parts if _looks_like_gene(p.strip())]


def build_gene_cache(conn) -> dict:
    """Build gene cache with filtering: single-gene names only."""
    # Phase 1: collect raw entries with table_scope
    raw_entries: dict[str, set[str]] = {}  # gene_lower -> {table_scope}
    raw_canonical: dict[str, str] = {}  # gene_lower -> best-case canonical name
    tables = sorted(VALID_TABLES)
    for table in tables:
        try:
            rows = conn.execute(
                'SELECT DISTINCT "Target Gene" FROM "{}" '
                'WHERE "Target Gene" IS NOT NULL AND "Target Gene" != \'\''.format(table)
            ).fetchall()
            for row in rows:
                raw = str(row[0]).strip()
                if not raw:
                    continue
                genes = _split_gene_entry(raw)
                for gene in genes:
                    key = gene.lower()
                    if key not in raw_entries:
                        raw_entries[key] = set()
                        raw_canonical[key] = gene
                    raw_entries[key].add(table)
        except Exception as exc:
            log.error("[gene] failed to query table %s: %s", table, exc)

    # Phase 2: build records
    records = []
    for key, table_set in raw_entries.items():
        canonical = raw_canonical[key]
        records.append({
            "canonical_name": canonical,
            "aliases": [canonical],
            "table_scope": sorted(table_set),
        })

    return {
        "built_at": _now_iso(),
        "source_tables": tables,
        "records": sorted(records, key=lambda r: r["canonical_name"].lower()),
    }


# ── EntityIndex builder ─────────────────────────────────────────────────────

def build_entity_cache(conn) -> dict:
    records: dict[tuple[str, str], dict] = {}
    tables = sorted(VALID_TABLES)

    def _merge(name: str, entity_type: str, aliases: list[str], table: str,
               source: str = "db_extract", taxonomy_id: str | None = None):
        key = (name, entity_type)
        if key in records:
            rec = records[key]
            rec["aliases"] = _unique_sorted(rec["aliases"] + aliases)
            if table and table not in rec["table_scope"]:
                rec["table_scope"].append(table)
                rec["table_scope"].sort()
            if taxonomy_id and not rec.get("taxonomy_id"):
                rec["taxonomy_id"] = taxonomy_id
        else:
            records[key] = {
                "canonical_name": name,
                "entity_type": entity_type,
                "aliases": _unique_sorted(aliases),
                "table_scope": [table] if table else [],
                "source": source,
                "taxonomy_id": taxonomy_id,
            }

    # Source 1: PostgreSQL DISTINCT Target Pest + Pest Order
    for table in tables:
        try:
            rows = conn.execute(
                'SELECT DISTINCT "Target Pest" FROM "{}" '
                'WHERE "Target Pest" IS NOT NULL AND "Target Pest" != \'\''.format(table)
            ).fetchall()
            for row in rows:
                pest = str(row[0]).strip()
                if pest:
                    _merge(pest, "species", [pest], table)
        except Exception as exc:
            log.error("[entity] failed to query Target Pest from %s: %s", table, exc)

        try:
            rows = conn.execute(
                'SELECT DISTINCT "Pest Order" FROM "{}" '
                'WHERE "Pest Order" IS NOT NULL AND "Pest Order" != \'\''.format(table)
            ).fetchall()
            for row in rows:
                order = str(row[0]).strip()
                if order:
                    _merge(order, "pest_order", [order], table)
        except Exception as exc:
            log.error("[entity] failed to query Pest Order from %s: %s", table, exc)

    # Source 2: species_alias_cache.json
    alias_cache = _load_species_aliases()
    alias_count = 0
    for name, payload in alias_cache.items():
        if not isinstance(payload, dict):
            continue
        aliases = [name]
        for key in ("synonyms", "common_names_en", "common_names_zh"):
            values = payload.get(key)
            if isinstance(values, list):
                aliases.extend(str(v) for v in values if v)
        _merge(name, "species", _unique_sorted(aliases), "",
               source="species_alias_cache",
               taxonomy_id=payload.get("tax_id"))
        alias_count += 1
    log.info("[entity] merged %d species from alias cache", alias_count)

    # Source 3: entity_normalization_latest (optional)
    normalization_available = False
    try:
        table_exists = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = 'entity_normalization_latest'
            ) AS exists
            """
        ).fetchone()
        if table_exists and table_exists["exists"]:
            rows = conn.execute(
                """
                SELECT entity_type, original_text, scientific_name, resolved_name,
                       match_method, confidence, hit_count
                FROM entity_normalization_latest
                ORDER BY hit_count DESC, updated_at DESC
                LIMIT 500
                """
            ).fetchall()
            norm_count = 0
            for row in rows:
                entity_type = str(row["entity_type"] or "species")
                canonical_name = str(
                    row["scientific_name"] or row["resolved_name"] or row["original_text"] or ""
                ).strip()
                if not canonical_name:
                    continue
                aliases = [canonical_name]
                for field_name in ("original_text", "resolved_name", "scientific_name"):
                    value = str(row[field_name] or "").strip()
                    if value:
                        aliases.append(value)
                _merge(canonical_name, entity_type, _unique_sorted(aliases), "",
                       source="entity_normalization_latest")
                norm_count += 1
            normalization_available = True
            log.info("[entity] merged %d records from entity_normalization_latest", norm_count)
        else:
            log.info("[entity] entity_normalization_latest table not found, skipping")
    except Exception as exc:
        log.warning("[entity] failed to query entity_normalization_latest: %s", exc)

    return {
        "built_at": _now_iso(),
        "source_tables": tables,
        "normalization_available": normalization_available,
        "records": sorted(records.values(), key=lambda r: (r["entity_type"], r["canonical_name"].lower())),
    }


# ── main ─────────────────────────────────────────────────────────────────────

def main():
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)

    log.info("Connecting to database...")
    try:
        conn = get_db()
    except Exception as exc:
        log.error("Failed to connect to database: %s", exc)
        log.error("Make sure PostgreSQL is running and database.py config is correct.")
        sys.exit(1)

    try:
        # GeneIndex
        log.info("Building gene index cache...")
        gene_data = build_gene_cache(conn)
        gene_path = _CACHE_DIR / "gene_index_cache.json"
        gene_path.write_text(json.dumps(gene_data, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("  → %d gene records written to %s", len(gene_data["records"]), gene_path)

        # EntityIndex
        log.info("Building entity index cache...")
        entity_data = build_entity_cache(conn)
        entity_path = _CACHE_DIR / "entity_index_cache.json"
        entity_path.write_text(json.dumps(entity_data, ensure_ascii=False, indent=2), encoding="utf-8")
        species_count = sum(1 for r in entity_data["records"] if r["entity_type"] == "species")
        order_count = sum(1 for r in entity_data["records"] if r["entity_type"] == "pest_order")
        log.info("  → %d records written (%d species, %d pest_order) to %s",
                 len(entity_data["records"]), species_count, order_count, entity_path)
    finally:
        try:
            conn.close()
        except Exception:
            pass

    log.info("Done.")


if __name__ == "__main__":
    main()
