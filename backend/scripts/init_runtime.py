"""Prepare runtime database objects once per deployment.

Run inside the container before the web workers start::

    python -m scripts.init_runtime

Request handlers never create or rebuild the search index. A full rebuild takes
far longer than the configured statement timeout, so doing it under a request
can only fail; it also lets several workers race on the same DDL. This script
serializes the work with a PostgreSQL advisory lock, is idempotent, and is safe
to run on every container start.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import FACET_VALUE_LIMIT, VALID_TABLES  # noqa: E402
from database import get_db, get_table_columns  # noqa: E402
from runtime_env import load_backend_env  # noqa: E402
from search_index import (  # noqa: E402
    SEARCH_INDEX_TABLE,
    ensure_search_index_schema,
    rebuild_search_index,
    reset_search_index_ready_cache,
)
from backend_operator.ai_workbench_repository import ensure_ai_workbench_schema  # noqa: E402
from backend_operator.ai_article_search_db import ensure_ai_article_search_db  # noqa: E402
from backend_operator.ai_reader_checkpoints import ensure_checkpoint_schema  # noqa: E402
from services.facet_query import facet_columns, fetch_facets  # noqa: E402

ADVISORY_LOCK_ID = 71940329
DEFAULT_WAIT_SECONDS = 120
RETRY_INTERVAL_SECONDS = 3


def _index_row_count(conn) -> int:
    row = conn.execute(f"SELECT COUNT(*) AS n FROM {SEARCH_INDEX_TABLE}").fetchone()
    return int(row["n"])


def _acquire_lock(conn, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    while True:
        row = conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (ADVISORY_LOCK_ID,)
        ).fetchone()
        if row["locked"]:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(1)


def _release_lock(conn) -> None:
    try:
        conn.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_ID,))
        conn.commit()
    except Exception:
        pass


def _warm_facets(conn) -> None:
    """Prime the facet query paths so the first user request is not a cold scan."""
    for table in sorted(VALID_TABLES):
        columns = get_table_columns(conn, table)
        facet_list = facet_columns(table, columns)
        if not facet_list:
            continue
        started = time.perf_counter()
        fetch_facets(conn, table, facet_list, value_limit=FACET_VALUE_LIMIT)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        print(f"[init_runtime] warmed {table} facets ({len(facet_list)} columns, {elapsed_ms} ms)")


def prepare(*, rebuild: bool = False, warm: bool = True, lock_timeout_seconds: float = 60) -> int:
    conn = get_db()
    try:
        # The search index needs more than the request-path statement budget.
        conn.execute("SET statement_timeout = 0")
        conn.execute("SET lock_timeout = 0")
        if not _acquire_lock(conn, lock_timeout_seconds):
            raise RuntimeError("another process is already preparing the runtime schema")

        ensure_ai_workbench_schema(conn)
        ensure_search_index_schema(conn)
        conn.commit()
        print("[init_runtime] AI workbench schema ready")

        # Reader tables must exist before several Reader workers start at once:
        # CREATE TABLE IF NOT EXISTS is not race-free across processes.
        ensure_ai_article_search_db()
        ensure_checkpoint_schema()
        print("[init_runtime] Reader tables ready")

        row_count = _index_row_count(conn)
        if rebuild or row_count == 0:
            total = rebuild_search_index(conn)
            print(f"[init_runtime] search index rebuilt ({total} rows)")
        else:
            print(f"[init_runtime] search index ready ({row_count} rows)")

        if warm:
            _warm_facets(conn)

        reset_search_index_ready_cache()
        return 0
    finally:
        _release_lock(conn)
        conn.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="rebuild the search index even when it is already populated",
    )
    parser.add_argument(
        "--skip-warm",
        action="store_true",
        help="skip the facet cache warm-up",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=DEFAULT_WAIT_SECONDS,
        help="seconds to keep retrying while the database is unreachable",
    )
    args = parser.parse_args(argv)

    load_backend_env()
    deadline = time.monotonic() + max(0.0, args.wait)
    while True:
        try:
            prepare(rebuild=args.rebuild, warm=not args.skip_warm)
            return 0
        except Exception as exc:  # noqa: BLE001 - startup must report the real cause
            if time.monotonic() >= deadline:
                print(f"[init_runtime] failed: {exc}", file=sys.stderr)
                return 1
            print(f"[init_runtime] retrying after: {exc}", file=sys.stderr)
            time.sleep(RETRY_INTERVAL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
