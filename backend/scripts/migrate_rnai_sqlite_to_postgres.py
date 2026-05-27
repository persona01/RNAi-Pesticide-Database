"""Controlled migration from the legacy SQLite RNAi database into PostgreSQL."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from psycopg import sql

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from runtime_env import load_backend_env, validate_required_env

load_backend_env()
validate_required_env(require_production_secrets=False)

from config import MIGRATION_SOURCE_SQLITE_PATH, VALID_TABLES
from database import get_db

AUTH_TABLES = ("users", "email_verification_codes")
TARGET_TABLES = tuple(sorted(VALID_TABLES)) + AUTH_TABLES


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


def sqlite_columns(sqlite_conn: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    return sqlite_conn.execute(f'PRAGMA table_info("{table}")').fetchall()


def sqlite_index_names(sqlite_conn: sqlite3.Connection, table: str) -> list[str]:
    rows = sqlite_conn.execute(f'PRAGMA index_list("{table}")').fetchall()
    return [row["name"] for row in rows]


def pg_column_type(sqlite_type: str, *, is_pk: bool = False) -> str:
    normalized = (sqlite_type or "").upper()
    if is_pk:
        return "BIGINT"
    if "INT" in normalized:
        return "BIGINT"
    if any(token in normalized for token in ("REAL", "FLOA", "DOUB")):
        return "DOUBLE PRECISION"
    if "BOOL" in normalized:
        return "BOOLEAN"
    if any(token in normalized for token in ("NUM", "DEC")):
        return "NUMERIC"
    return "TEXT"


def target_column_type(table: str, column_name: str, sqlite_type: str, *, is_pk: bool = False) -> str:
    if table == "users" and column_name == "is_active":
        return "BOOLEAN"
    if table == "email_verification_codes" and column_name == "used":
        return "BOOLEAN"
    return pg_column_type(sqlite_type, is_pk=is_pk)


def ensure_target_table(pg_conn, sqlite_conn: sqlite3.Connection, table: str) -> None:
    columns = sqlite_columns(sqlite_conn, table)
    if not columns:
        raise RuntimeError(f"SQLite table {table} has no columns.")

    definitions = []
    primary_keys = []
    for column in columns:
        name = column["name"]
        column_type = target_column_type(table, name, column["type"], is_pk=bool(column["pk"]))
        definition = sql.SQL("{} {}").format(sql.Identifier(name), sql.SQL(column_type))
        if column["pk"]:
            definition += sql.SQL(" NOT NULL")
            primary_keys.append(name)
        definitions.append(definition)

    if primary_keys:
        definitions.append(
            sql.SQL("PRIMARY KEY ({})").format(
                sql.SQL(", ").join(sql.Identifier(name) for name in primary_keys)
            )
        )

    pg_conn.execute(
        sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(definitions),
        ).as_string(pg_conn._conn)
    )

    if table == "users":
        pg_conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique ON users (email)"
        )
    if any(column["name"] == "row_id" for column in columns):
        pg_conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({})").format(
                sql.Identifier(f"idx_{table}_row_id"),
                sql.Identifier(table),
                sql.Identifier("row_id"),
            ).as_string(pg_conn._conn)
        )


def copy_table(pg_conn, sqlite_conn: sqlite3.Connection, table: str, *, truncate_target: bool) -> int:
    columns = sqlite_columns(sqlite_conn, table)
    if not columns:
        return 0

    if truncate_target:
        pg_conn.execute(
            sql.SQL("TRUNCATE TABLE {}").format(sql.Identifier(table)).as_string(pg_conn._conn)
        )

    source_rows = sqlite_conn.execute(f'SELECT * FROM "{table}"').fetchall()
    column_names = [column["name"] for column in columns]
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in column_names)
    insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(name) for name in column_names),
        placeholders,
    ).as_string(pg_conn._conn)

    for row in source_rows:
        pg_conn.execute(insert_sql, tuple(row[name] for name in column_names))

    pk_columns = [column["name"] for column in columns if column["pk"]]
    if len(pk_columns) == 1:
        pk_column = pk_columns[0]
        pg_conn.execute(
            sql.SQL(
                """
                SELECT setval(
                    pg_get_serial_sequence(%s, %s),
                    COALESCE((SELECT MAX({pk}) FROM {table}), 0),
                    COALESCE((SELECT MAX({pk}) FROM {table}), 0) > 0
                )
                """
            ).format(
                pk=sql.Identifier(pk_column),
                table=sql.Identifier(table),
            ).as_string(pg_conn._conn),
            (table, pk_column),
        )

    return len(source_rows)


def migrate(sqlite_path: Path, *, truncate_target: bool) -> dict:
    sqlite_conn = sqlite_connect(sqlite_path)
    pg_conn = get_db()
    try:
        source_tables = list_sqlite_tables(sqlite_conn)
        included = [table for table in TARGET_TABLES if table in source_tables]
        excluded = [table for table in source_tables if table not in TARGET_TABLES]

        report = {
            "sqlite_path": str(sqlite_path),
            "source_tables": source_tables,
            "included_tables": included,
            "excluded_tables": excluded,
            "copied_rows": {},
            "sqlite_indexes": {table: sqlite_index_names(sqlite_conn, table) for table in included},
        }

        for table in included:
            ensure_target_table(pg_conn, sqlite_conn, table)
            report["copied_rows"][table] = copy_table(
                pg_conn,
                sqlite_conn,
                table,
                truncate_target=truncate_target,
            )

        pg_conn.commit()
        return report
    except Exception:
        pg_conn.rollback()
        raise
    finally:
        pg_conn.close()
        sqlite_conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", default=MIGRATION_SOURCE_SQLITE_PATH)
    parser.add_argument(
        "--truncate-target",
        action="store_true",
        help="Delete target table rows before copying. This never drops tables.",
    )
    args = parser.parse_args()

    sqlite_path = Path(args.sqlite)
    if not sqlite_path.exists():
        raise FileNotFoundError(sqlite_path)

    report = migrate(sqlite_path, truncate_target=args.truncate_target)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
