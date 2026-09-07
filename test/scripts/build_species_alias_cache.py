# -*- coding: utf-8 -*-
"""Offline script to build species_alias_cache.json.

Queries PostgreSQL for unique species, then enriches each with:
  - NCBI: tax_id, English synonyms, English common names
  - GBIF: Chinese vernacular names

Usage:
    cd backend
    python scripts/build_species_alias_cache.py

The script supports resume: existing entries in the cache are skipped
unless older than EXPIRE_DAYS.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Ensure backend is on the path
_SCRIPT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(_BACKEND_DIR))

from runtime_env import load_backend_env
load_backend_env()

from config import VALID_TABLES
from database import get_db
from backend_operator.ncbi_maintenance import (
    NcbiEutilsClient,
    PersistentJsonCache,
    RateLimiter,
    fetch_chinese_names_gbif,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

_CACHE_PATH = _BACKEND_DIR.parent / "test" / "backend_operator" / "species_alias_cache.json"
_NCBi_CACHE_PATH = _BACKEND_DIR.parent / "test" / "backend_operator" / "ncbi_cache.json"
_EXPIRE_DAYS = 30


# ---------------------------------------------------------------------------
# Step 1: extract unique species from PostgreSQL
# ---------------------------------------------------------------------------

def extract_unique_species() -> set[str]:
    """Return the set of unique Target Pest values across all 5 tables."""
    species: set[str] = set()
    conn = None
    try:
        conn = get_db()
        for table in sorted(VALID_TABLES):
            try:
                rows = conn.execute(
                    'SELECT DISTINCT "Target Pest" FROM "{}" '
                    'WHERE "Target Pest" IS NOT NULL AND "Target Pest" != \'\''.format(table)
                ).fetchall()
                for row in rows:
                    name = str(row[0]).strip()
                    if name:
                        species.add(name)
                log.info("Table %s: %d unique species so far", table, len(species))
            except Exception as exc:
                log.warning("Failed to read Target Pest from %s: %s", table, exc)
    except Exception as exc:
        log.error("Database connection failed: %s", exc)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    log.info("Total unique species from DB: %d", len(species))
    return species


# ---------------------------------------------------------------------------
# Step 2 & 3: NCBI + GBIF enrichment
# ---------------------------------------------------------------------------

def load_existing_cache() -> dict:
    if _CACHE_PATH.exists():
        try:
            data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def save_cache(cache: dict) -> None:
    _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _CACHE_PATH.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def is_expired(entry: dict, days: int = _EXPIRE_DAYS) -> bool:
    fetched = entry.get("fetched_at", "")
    if not fetched:
        return True
    try:
        dt = datetime.fromisoformat(fetched.replace("Z", "+00:00"))
        return dt < datetime.now(timezone.utc) - timedelta(days=days)
    except Exception:
        return True


def enrich_species(
    species_name: str,
    ncbi_client: NcbiEutilsClient,
    gbif_session,
) -> dict:
    """Fetch all alias data for a single species."""
    result: dict = {
        "tax_id": None,
        "synonyms": [],
        "common_names_en": [],
        "common_names_zh": [],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }

    # NCBI: tax_id
    tax_id = ncbi_client.fetch_taxid(species_name)
    if tax_id:
        result["tax_id"] = str(tax_id)

        # NCBI: synonyms + English common names
        aliases = ncbi_client.fetch_aliases(tax_id)
        if aliases:
            result["synonyms"] = aliases.get("synonyms", [])
            result["common_names_en"] = aliases.get("common_names", [])

    # GBIF: Chinese names
    try:
        zh_names = fetch_chinese_names_gbif(species_name, session=gbif_session)
        result["common_names_zh"] = zh_names
    except Exception as exc:
        log.debug("GBIF failed for %s: %s", species_name, exc)

    return result


def main() -> None:
    log.info("=== Building species_alias_cache.json ===")

    # Step 1
    all_species = extract_unique_species()
    if not all_species:
        log.error("No species found in database. Aborting.")
        return

    # Load existing cache for resume
    cache = load_existing_cache()
    log.info("Existing cache entries: %d", len(cache))

    # Determine which species need processing
    to_process = []
    for sp in sorted(all_species):
        if sp not in cache or is_expired(cache[sp]):
            to_process.append(sp)
    log.info("Species to process: %d (skipping %d cached)", len(to_process), len(all_species) - len(to_process))

    if not to_process:
        log.info("All species already cached and fresh. Nothing to do.")
        return

    # Initialize clients
    ncbi_cache = PersistentJsonCache(str(_NCBi_CACHE_PATH))
    ncbi_client = NcbiEutilsClient(cache=ncbi_cache, limiter=RateLimiter(3.0))
    import requests as _req
    gbif_session = _req.Session()

    processed = 0
    try:
        for sp in to_process:
            try:
                entry = enrich_species(sp, ncbi_client, gbif_session)
                cache[sp] = entry
                processed += 1

                if processed % 10 == 0:
                    save_cache(cache)
                    ncbi_cache.save()
                    log.info(
                        "Progress: %d/%d (%.0f%%) - last: %s",
                        processed, len(to_process),
                        processed / len(to_process) * 100,
                        sp,
                    )
            except Exception as exc:
                log.warning("Error processing %s: %s", sp, exc)
                cache[sp] = {
                    "tax_id": None,
                    "synonyms": [],
                    "common_names_en": [],
                    "common_names_zh": [],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "error": str(exc)[:200],
                }
    finally:
        # Final save
        save_cache(cache)
        ncbi_cache.save()
        ncbi_client.close()
        gbif_session.close()

    log.info("=== Done. Processed %d species. Cache saved to %s ===", processed, _CACHE_PATH)


if __name__ == "__main__":
    main()
