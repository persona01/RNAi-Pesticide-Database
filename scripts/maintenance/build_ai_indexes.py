"""Build static cache files for GeneIndex and EntityIndex.

Run this script whenever the database contents change (new genes, species, etc.)
to refresh the cached indexes used by the AI assistant at runtime.

Usage:
    python scripts/maintenance/build_ai_indexes.py

Output:
    ai_indexes_cache/gene_index_cache.json
    ai_indexes_cache/entity_index_cache.json
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(_BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from config import VALID_TABLES  # noqa: E402
from database import get_db, get_table_columns  # noqa: E402
from services.ai_indexes.gene_filters import should_exclude_gene_record  # noqa: E402
from services.ai_indexes.entity_record_lookup import build_entity_record_lookup  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

_CACHE_DIR = _BACKEND_DIR / "ai_indexes_cache"
_ALIAS_CACHE_PATH = _BACKEND_DIR.parent / "data" / "reference_caches" / "species_alias_cache.json"
_CSV_SPECIES_PATH = _BACKEND_DIR / "outer_reference" / "data" / "species_chinese_names.csv"


# ── helpers ──────────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_species_aliases() -> dict:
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

_AND_SEMI_RE = re.compile(r"\s*(?:;|\band\b)\s*", re.IGNORECASE)
_DNA_RE = re.compile(r"^[ATCGatcg\s]{20,}$")
_MAX_GENE_LEN = 80


def _looks_like_gene(name: str) -> bool:
    if not name or len(name) > _MAX_GENE_LEN:
        return False
    tokens = name.split()
    if len(tokens) > 4:
        return False
    if _DNA_RE.match(name):
        return False
    return True


def _split_gene_entry(raw: str) -> list[str]:
    text = raw.strip()
    if not text:
        return []
    if "\n" in text:
        results = []
        for line in text.split("\n"):
            results.extend(_split_gene_entry(line))
        return results
    if len(text) > _MAX_GENE_LEN:
        return []
    comma_parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(comma_parts) > 1 and all(_looks_like_gene(p) for p in comma_parts):
        results = []
        for p in comma_parts:
            results.extend(_split_gene_entry(p))
        return results
    parts = _AND_SEMI_RE.split(text)
    return [p.strip() for p in parts if _looks_like_gene(p.strip())]


def build_gene_cache(conn) -> dict:
    raw_entries: dict[str, set[str]] = {}
    raw_canonical: dict[str, str] = {}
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
                    if should_exclude_gene_record(gene):
                        continue
                    key = gene.lower()
                    if key not in raw_entries:
                        raw_entries[key] = set()
                        raw_canonical[key] = gene
                    raw_entries[key].add(table)
        except Exception as exc:
            log.error("[gene] failed to query table %s: %s", table, exc)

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

    # Source 2: species_alias_cache.json (NCBI + GBIF aliases)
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

    # Source 2b: species_chinese_names.csv (human-curated Chinese names)
    csv_merged = 0
    if _CSV_SPECIES_PATH.exists():
        try:
            csv_zh_map: dict[str, list[str]] = {}
            with open(_CSV_SPECIES_PATH, encoding="gbk") as f:
                for row in csv.DictReader(f):
                    name = row.get("\u5b66\u540d", "").strip()
                    zh_names = [
                        row.get(k, "").strip()
                        for k in ("\u4e2d\u6587\u540d1", "\u4e2d\u6587\u540d2", "\u4e2d\u6587\u540d3")
                        if row.get(k, "").strip()
                    ]
                    if name and zh_names:
                        csv_zh_map[name.lower()] = zh_names
            for key, rec in records.items():
                if rec.get("entity_type") != "species":
                    continue
                canonical_lower = rec["canonical_name"].lower()
                # Exact match first, then try prefix match (handles "T. urticae" vs "T. urticae Koch")
                zh = csv_zh_map.get(canonical_lower)
                if zh is None:
                    for csv_key, csv_zh in csv_zh_map.items():
                        if canonical_lower.startswith(csv_key) or csv_key.startswith(canonical_lower):
                            zh = csv_zh
                            break
                if zh:
                    rec["aliases"] = _unique_sorted(rec["aliases"] + zh)
                    csv_merged += 1
            log.info("[entity] merged Chinese names for %d species from CSV", csv_merged)
        except Exception as exc:
            log.warning("[entity] failed to read species_chinese_names.csv: %s", exc)
    else:
        log.info("[entity] species_chinese_names.csv not found, skipping")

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

    # Remove compound species entries (multiple species in one field)
    _COMPOUND_DELIMS = {",", "\u3001"}
    compound_keys = [
        key for key, rec in list(records.items())
        if rec.get("entity_type") == "species"
        and any(d in rec["canonical_name"] for d in _COMPOUND_DELIMS)
    ]
    for key in compound_keys:
        name = records[key]["canonical_name"]
        del records[key]
        log.info("[entity] removed compound species: %s", name)
    if compound_keys:
        log.info("[entity] removed %d compound species entries", len(compound_keys))

    return {
        "built_at": _now_iso(),
        "source_tables": tables,
        "normalization_available": normalization_available,
        "records": sorted(records.values(), key=lambda r: (r["entity_type"], r["canonical_name"].lower())),
    }


# ── main ─────────────────────────────────────────────────────────────────────

def _entity_database_rows(conn):
    for table in sorted(VALID_TABLES):
        columns = set(get_table_columns(conn, table))
        if "row_id" not in columns:
            continue
        for entity_type, column in (("species", "Target Pest"), ("pest_order", "Pest Order")):
            if column not in columns:
                continue
            rows = conn.execute(
                f'SELECT row_id, "{column}" AS raw_value FROM "{table}" '
                f'WHERE "{column}" IS NOT NULL ORDER BY row_id'
            ).fetchall()
            for row in rows:
                yield {"entity_type": entity_type, "table": table,
                       "row_id": row["row_id"], "raw_value": row["raw_value"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build AI indexes and their database record lookup")
    parser.add_argument("--entity-lookup-only", action="store_true",
                        help="Build only the entity record lookup from the existing entity index cache")
    args = parser.parse_args(argv)
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)

    log.info("Connecting to database...")
    try:
        conn = get_db()
    except Exception as exc:
        log.error("Failed to connect to database: %s", exc)
        log.error("Make sure PostgreSQL is running and database.py config is correct.")
        sys.exit(1)

    try:
        entity_path = _CACHE_DIR / "entity_index_cache.json"
        if args.entity_lookup_only:
            entity_data = json.loads(entity_path.read_text(encoding="utf-8"))
        else:
            log.info("Building gene index cache...")
            gene_data = build_gene_cache(conn)
            gene_path = _CACHE_DIR / "gene_index_cache.json"
            gene_path.write_text(json.dumps(gene_data, ensure_ascii=False, indent=2), encoding="utf-8")
            log.info("  \u2192 %d gene records written to %s", len(gene_data["records"]), gene_path)

            log.info("Building entity index cache...")
            entity_data = build_entity_cache(conn)
            entity_path.write_text(json.dumps(entity_data, ensure_ascii=False, indent=2), encoding="utf-8")
            species_count = sum(1 for r in entity_data["records"] if r["entity_type"] == "species")
            order_count = sum(1 for r in entity_data["records"] if r["entity_type"] == "pest_order")
            log.info("  \u2192 %d records written (%d species, %d pest_order) to %s",
                     len(entity_data["records"]), species_count, order_count, entity_path)

        lookup = build_entity_record_lookup(entity_data, _entity_database_rows(conn))
        lookup["built_at"] = _now_iso()
        lookup_path = _CACHE_DIR / "entity_record_lookup_cache.json"
        lookup_path.write_text(json.dumps(lookup, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("  \u2192 %d species names and %d database rows written to %s",
                 len(lookup["raw_to_canonical"]["species"]),
                 sum(len(rows) for rows in lookup["raw_to_records"]["species"].values()), lookup_path)
    finally:
        try:
            conn.close()
        except Exception:
            pass

    log.info("Done.")


if __name__ == "__main__":
    main()
