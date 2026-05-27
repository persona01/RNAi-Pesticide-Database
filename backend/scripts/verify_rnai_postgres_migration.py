"""Verify migrated SQLite tables against PostgreSQL with inventory and samples."""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from runtime_env import load_backend_env, validate_required_env

load_backend_env()
validate_required_env(require_production_secrets=False)

from config import MIGRATION_SOURCE_SQLITE_PATH, VALID_TABLES
from database import get_db, get_table_columns

AUTH_TABLES = ("users", "email_verification_codes")
TARGET_TABLES = tuple(sorted(VALID_TABLES)) + AUTH_TABLES
SAMPLE_SIZE = 3


def sqlite_connect(source: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(source.as_posix())
    conn.row_factory = sqlite3.Row
    return conn


def list_sqlite_tables(sqlite_conn: sqlite3.Connection) -> list[str]:
    rows = sqlite_conn.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
        """
    ).fetchall()
    return [row["name"] for row in rows]


def sample_rows_sqlite(sqlite_conn: sqlite3.Connection, table: str) -> list[dict]:
    rows = sqlite_conn.execute(f'SELECT * FROM "{table}" ORDER BY 1 ASC').fetchall()
    if not rows:
        return []
    deterministic = [dict(row) for row in rows[:SAMPLE_SIZE]]
    boundary = [dict(row) for row in rows[-SAMPLE_SIZE:]]
    random.seed(f"rnai-migration:{table}")
    picked = [dict(row) for row in random.sample(rows, min(SAMPLE_SIZE, len(rows)))]
    return deterministic + boundary + picked


def sample_rows_postgres(pg_conn, table: str, key_column: str | None) -> list[dict]:
    order_sql = f'"{key_column}" ASC' if key_column else "1 ASC"
    rows = pg_conn.execute(f'SELECT * FROM "{table}" ORDER BY {order_sql} LIMIT 9').fetchall()
    return [dict(row) for row in rows]


def get_postgres_constraints(pg_conn, table: str) -> dict:
    constraints = pg_conn.execute(
        """
        SELECT constraint_name, constraint_type
        FROM information_schema.table_constraints
        WHERE table_schema = 'public' AND table_name = %s
        ORDER BY constraint_name
        """,
        (table,),
    ).fetchall()
    indexes = pg_conn.execute(
        """
        SELECT indexname
        FROM pg_indexes
        WHERE schemaname = 'public' AND tablename = %s
        ORDER BY indexname
        """,
        (table,),
    ).fetchall()
    return {
        "constraints": [dict(row) for row in constraints],
        "indexes": [row["indexname"] for row in indexes],
    }


def verify(sqlite_path: Path) -> tuple[dict, bool]:
    sqlite_conn = sqlite_connect(sqlite_path)
    pg_conn = get_db()
    ok = True
    try:
        source_tables = list_sqlite_tables(sqlite_conn)
        included = [table for table in TARGET_TABLES if table in source_tables]
        excluded = [table for table in source_tables if table not in TARGET_TABLES]
        report = {
            "sqlite_path": str(sqlite_path),
            "source_tables": source_tables,
            "included_tables": included,
            "excluded_tables": excluded,
            "tables": {},
        }

        for table in included:
            sqlite_count = sqlite_conn.execute(f'SELECT COUNT(*) AS cnt FROM "{table}"').fetchone()["cnt"]
            postgres_count = pg_conn.execute(f'SELECT COUNT(*) AS cnt FROM "{table}"').fetchone()["cnt"]
            columns = get_table_columns(pg_conn, table)
            key_column = "row_id" if "row_id" in columns else (columns[0] if columns else None)
            table_ok = sqlite_count == postgres_count and len(columns) > 0
            ok = ok and table_ok
            report["tables"][table] = {
                "sqlite_count": sqlite_count,
                "postgres_count": postgres_count,
                "matched": table_ok,
                "columns": columns,
                "sqlite_samples": sample_rows_sqlite(sqlite_conn, table),
                "postgres_samples": sample_rows_postgres(pg_conn, table, key_column),
                "postgres_schema": get_postgres_constraints(pg_conn, table),
            }

        return report, ok
    finally:
        sqlite_conn.close()
        pg_conn.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    sqlite_path = Path(MIGRATION_SOURCE_SQLITE_PATH)
    if not sqlite_path.exists():
        raise FileNotFoundError(sqlite_path)

    report, ok = verify(sqlite_path)
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
