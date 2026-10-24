from __future__ import annotations

import hashlib
from functools import lru_cache
import re
from threading import Lock
from typing import Sequence

from config import VALID_TABLES
from database import get_db, normalize_reference_text
from schema_service import get_table_columns
from search_text import normalize_search_text
from sql_utils import build_select_clause, quote_identifier

SEARCH_INDEX_TABLE = "search_index"
_TOKEN_SPLIT_RE = re.compile(r"[;,]")
_SEARCH_INDEX_READY_LOCK = Lock()
_SEARCH_INDEX_SCHEMA_READY = False
# Set once per process after the request path confirms the index is usable.
_SEARCH_INDEX_READY = False


def _value_hash(value: str) -> str:
    return hashlib.md5(value.encode("utf-8")).hexdigest()


def _search_index_has_column(conn, column_name: str) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = %s
          AND column_name = %s
        LIMIT 1
        """,
        (SEARCH_INDEX_TABLE, column_name),
    ).fetchone()
    return row is not None


def _search_index_has_extension(conn, extension_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM pg_extension WHERE extname = %s LIMIT 1",
        (extension_name,),
    ).fetchone()
    return row is not None


def _migrate_search_index_schema(conn) -> None:
    if _search_index_has_column(conn, "value_hash"):
        conn.execute(
            f"DROP INDEX IF EXISTS {quote_identifier('idx_search_index_table_column_norm')}"
        )
        conn.execute(
            f"""
            CREATE INDEX IF NOT EXISTS {quote_identifier('idx_search_index_table_column_hash')}
            ON {quote_identifier(SEARCH_INDEX_TABLE)}
            ({quote_identifier("table_name")}, {quote_identifier("column_name")}, {quote_identifier("value_hash")})
            """
        )
        return

    conn.execute(
        f"ALTER TABLE {quote_identifier(SEARCH_INDEX_TABLE)} ADD COLUMN {quote_identifier('value_hash')} TEXT"
    )
    conn.execute(
        f"""
        UPDATE {quote_identifier(SEARCH_INDEX_TABLE)}
        SET {quote_identifier('value_hash')} = md5(COALESCE({quote_identifier('normalized_value')}, ''))
        WHERE {quote_identifier('value_hash')} IS NULL
        """
    )
    conn.execute(
        f"ALTER TABLE {quote_identifier(SEARCH_INDEX_TABLE)} ALTER COLUMN {quote_identifier('value_hash')} SET NOT NULL"
    )
    conn.execute(
        f"ALTER TABLE {quote_identifier(SEARCH_INDEX_TABLE)} DROP CONSTRAINT IF EXISTS {quote_identifier('search_index_pkey')}"
    )
    conn.execute(
        f"DROP INDEX IF EXISTS {quote_identifier('idx_search_index_table_column_norm')}"
    )
    conn.execute(
        f"""
        ALTER TABLE {quote_identifier(SEARCH_INDEX_TABLE)}
        ADD CONSTRAINT {quote_identifier('search_index_pkey')}
        PRIMARY KEY (
            {quote_identifier('table_name')},
            {quote_identifier('row_id')},
            {quote_identifier('column_name')},
            {quote_identifier('value_hash')}
        )
        """
    )


def ensure_search_index_schema(conn) -> None:
    if not _search_index_has_extension(conn, "pg_trgm"):
        try:
            conn.execute("CREATE EXTENSION pg_trgm")
        except Exception:
            if not _search_index_has_extension(conn, "pg_trgm"):
                raise
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {quote_identifier(SEARCH_INDEX_TABLE)} (
            {quote_identifier("table_name")} TEXT NOT NULL,
            {quote_identifier("row_id")} TEXT NOT NULL,
            {quote_identifier("column_name")} TEXT NOT NULL,
            {quote_identifier("display_value")} TEXT NOT NULL,
            {quote_identifier("normalized_value")} TEXT NOT NULL,
            {quote_identifier("value_hash")} TEXT NOT NULL,
            PRIMARY KEY (
                {quote_identifier("table_name")},
                {quote_identifier("row_id")},
                {quote_identifier("column_name")},
                {quote_identifier("value_hash")}
            )
        )
        """
    )
    _migrate_search_index_schema(conn)
    conn.execute(
        f"""
        CREATE INDEX IF NOT EXISTS {quote_identifier("idx_search_index_lookup")}
        ON {quote_identifier(SEARCH_INDEX_TABLE)}
        ({quote_identifier("table_name")}, {quote_identifier("column_name")}, {quote_identifier("row_id")})
        """
    )
    conn.execute(
        f"""
        CREATE INDEX IF NOT EXISTS {quote_identifier("idx_search_index_normalized")}
        ON {quote_identifier(SEARCH_INDEX_TABLE)}
        USING GIN ({quote_identifier("normalized_value")} gin_trgm_ops)
        """
    )
    conn.execute(
        f"""
        CREATE INDEX IF NOT EXISTS {quote_identifier("idx_search_index_table_column_hash")}
        ON {quote_identifier(SEARCH_INDEX_TABLE)}
        ({quote_identifier("table_name")}, {quote_identifier("column_name")}, {quote_identifier("value_hash")})
        """
    )


def ensure_search_index_ready(conn) -> None:
    """Build the index if it is missing. Deployment-time only, never per request."""
    global _SEARCH_INDEX_SCHEMA_READY, _SEARCH_INDEX_READY
    with _SEARCH_INDEX_READY_LOCK:
        if not _SEARCH_INDEX_SCHEMA_READY:
            ensure_search_index_schema(conn)
            _SEARCH_INDEX_SCHEMA_READY = True
        row_exists = conn.execute(
            f"SELECT 1 FROM {quote_identifier(SEARCH_INDEX_TABLE)} LIMIT 1"
        ).fetchone()
        if row_exists:
            _SEARCH_INDEX_READY = True
            return
        rebuild_search_index(conn)
        _SEARCH_INDEX_READY = True


def reset_search_index_ready_cache() -> None:
    """Forget the per-process readiness flag (used after a rebuild or drop)."""
    global _SEARCH_INDEX_READY
    with _SEARCH_INDEX_READY_LOCK:
        _SEARCH_INDEX_READY = False


def search_index_ready(conn) -> bool:
    """Read-only readiness probe for request handlers.

    Requests must never build the index: a rebuild takes far longer than the
    configured statement timeout, so it can only fail under load. When the index
    is absent or empty the caller returns a retryable error instead.
    """
    global _SEARCH_INDEX_READY
    if _SEARCH_INDEX_READY:
        return True
    with _SEARCH_INDEX_READY_LOCK:
        if _SEARCH_INDEX_READY:
            return True
        exists = conn.execute(
            "SELECT to_regclass(%s) AS name",
            (f"public.{SEARCH_INDEX_TABLE}",),
        ).fetchone()["name"]
        if not exists:
            return False
        populated = conn.execute(
            f"SELECT 1 FROM {quote_identifier(SEARCH_INDEX_TABLE)} LIMIT 1"
        ).fetchone()
        _SEARCH_INDEX_READY = populated is not None
        return _SEARCH_INDEX_READY


def _tokenize_value(value) -> list[str]:
    if value is None:
        return []

    text = normalize_reference_text(value)
    if not isinstance(text, str):
        text = str(text)
    text = text.strip()
    if not text:
        return []

    tokens = {text}
    for part in _TOKEN_SPLIT_RE.split(text):
        part = part.strip()
        if part:
            tokens.add(part)
    return [token for token in tokens if token]


def rebuild_search_index(conn, tables: Sequence[str] | None = None, chunk_size: int = 5000) -> int:
    ensure_search_index_schema(conn)
    target_tables = [table for table in (tables or VALID_TABLES) if table in VALID_TABLES]

    conn.execute(f"TRUNCATE TABLE {quote_identifier(SEARCH_INDEX_TABLE)}")

    insert_sql = f"""
        INSERT INTO {quote_identifier(SEARCH_INDEX_TABLE)} (
            {quote_identifier("table_name")},
            {quote_identifier("row_id")},
            {quote_identifier("column_name")},
            {quote_identifier("display_value")},
            {quote_identifier("normalized_value")},
            {quote_identifier("value_hash")}
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
    """

    total_rows = 0
    batch = []
    insert_cursor = conn.cursor()
    try:
        for table in target_tables:
            if table not in VALID_TABLES:
                continue
            columns = [col for col in get_table_columns(conn, table) if col != "row_id"]
            if not columns:
                continue

            select_sql = build_select_clause(["row_id", *columns])
            source_cursor = conn.execute(f"SELECT {select_sql} FROM {quote_identifier(table)}")
            while True:
                rows = source_cursor.fetchmany(chunk_size)
                if not rows:
                    break
                for row in rows:
                    row_id = row["row_id"]
                    for column in columns:
                        raw_value = row.get(column)
                        for token in _tokenize_value(raw_value):
                            normalized_value = normalize_search_text(token)
                            if not normalized_value:
                                continue
                            batch.append(
                                (
                                    table,
                                    row_id,
                                    column,
                                    token,
                                    normalized_value,
                                    _value_hash(normalized_value),
                                )
                            )
                            if len(batch) >= chunk_size:
                                insert_cursor.executemany(insert_sql, batch)
                                total_rows += len(batch)
                                batch.clear()

        if batch:
            insert_cursor.executemany(insert_sql, batch)
            total_rows += len(batch)
            batch.clear()

        conn.commit()
        clear_search_index_cache()
        return total_rows
    except Exception:
        conn.rollback()
        raise
    finally:
        insert_cursor.close()


def build_search_index_row_clause(table: str, all_columns: Sequence[str], q: str, column: str, row_id_column: str = "row_id"):
    normalized_q = normalize_search_text(q)
    if not normalized_q:
        return "", []

    if column and column in all_columns:
        search_fields = [column]
    else:
        search_fields = [field for field in all_columns if field != row_id_column]

    if not search_fields:
        return "", []

    placeholders = ", ".join(["%s"] * len(search_fields))
    clause = (
        f'{quote_identifier(row_id_column)} IN ('
        f'SELECT DISTINCT {quote_identifier("row_id")} '
        f'FROM {quote_identifier(SEARCH_INDEX_TABLE)} '
        f'WHERE {quote_identifier("table_name")} = %s '
        f'AND {quote_identifier("column_name")} IN ({placeholders}) '
        f'AND {quote_identifier("normalized_value")} LIKE %s'
        f')'
    )
    params = [table, *search_fields, f"%{normalized_q}%"]
    return clause, params


def build_search_index_clause(table: str, all_columns: Sequence[str], q: str, column: str, row_id_column: str = "row_id"):
    return build_search_index_row_clause(table, all_columns, q, column, row_id_column)


def build_search_index_clause_for_fields(table: str, fields: Sequence[str], q: str, row_id_column: str = "row_id"):
    normalized_q = normalize_search_text(q)
    if not normalized_q:
        return "", []

    search_fields = [field for field in fields if field and field != row_id_column]
    if not search_fields:
        return "", []

    placeholders = ", ".join(["%s"] * len(search_fields))
    clause = (
        f'{quote_identifier(row_id_column)} IN ('
        f'SELECT DISTINCT {quote_identifier("row_id")} '
        f'FROM {quote_identifier(SEARCH_INDEX_TABLE)} '
        f'WHERE {quote_identifier("table_name")} = %s '
        f'AND {quote_identifier("column_name")} IN ({placeholders}) '
        f'AND {quote_identifier("normalized_value")} LIKE %s'
        f')'
    )
    params = [table, *search_fields, f"%{normalized_q}%"]
    return clause, params


def search_index_counts(conn, table_names: Sequence[str], fields: Sequence[str], q: str) -> dict[str, int]:
    normalized_q = normalize_search_text(q)
    if not normalized_q:
        return {table: 0 for table in table_names}

    valid_tables = [table for table in table_names if table in VALID_TABLES]
    search_fields = [field for field in fields if field and field != "row_id"]
    if not valid_tables or not search_fields:
        return {table: 0 for table in table_names}

    placeholders_tables = ", ".join(["%s"] * len(valid_tables))
    placeholders_fields = ", ".join(["%s"] * len(search_fields))
    sql = f"""
        SELECT {quote_identifier("table_name")} AS table_name,
               COUNT(DISTINCT {quote_identifier("row_id")}) AS cnt
        FROM {quote_identifier(SEARCH_INDEX_TABLE)}
        WHERE {quote_identifier("table_name")} IN ({placeholders_tables})
          AND {quote_identifier("column_name")} IN ({placeholders_fields})
          AND {quote_identifier("normalized_value")} LIKE %s
        GROUP BY {quote_identifier("table_name")}
    """
    params = [*valid_tables, *search_fields, f"%{normalized_q}%"]
    rows = conn.execute(sql, params).fetchall()
    counts = {table: 0 for table in table_names}
    for row in rows:
        counts[row["table_name"]] = int(row["cnt"])
    return counts


def search_index_suggestions(conn, table_names: Sequence[str], fields: Sequence[str], q: str, limit: int = 10) -> list[str]:
    normalized_q = normalize_search_text(q)
    if not normalized_q:
        return []

    valid_tables = [table for table in table_names if table in VALID_TABLES]
    search_fields = [field for field in fields if field and field != "row_id"]
    if not valid_tables or not search_fields:
        return []

    placeholders_tables = ", ".join(["%s"] * len(valid_tables))
    placeholders_fields = ", ".join(["%s"] * len(search_fields))
    sql = f"""
        SELECT DISTINCT {quote_identifier("display_value")} AS value
        FROM {quote_identifier(SEARCH_INDEX_TABLE)}
        WHERE {quote_identifier("table_name")} IN ({placeholders_tables})
          AND {quote_identifier("column_name")} IN ({placeholders_fields})
          AND {quote_identifier("normalized_value")} LIKE %s
        ORDER BY {quote_identifier("display_value")} ASC
        LIMIT %s
    """
    params = [*valid_tables, *search_fields, f"%{normalized_q}%", limit]
    rows = conn.execute(sql, params).fetchall()
    return [str(row["value"]) for row in rows if row["value"]]


@lru_cache(maxsize=256)
def _fuzzy_cache_data(table: str, field: str):
    conn = get_db()
    try:
        rows = conn.execute(
            f"""
            SELECT {quote_identifier("row_id")},
                   {quote_identifier("normalized_value")},
                   {quote_identifier("display_value")}
            FROM {quote_identifier(SEARCH_INDEX_TABLE)}
            WHERE {quote_identifier("table_name")} = %s
              AND {quote_identifier("column_name")} = %s
            """,
            (table, field),
        ).fetchall()

        unique_vals_map = {}
        normalized_vals_map = {}
        for row in rows:
            row_id = row["row_id"]
            display_val = str(row["display_value"])
            normalized_val = str(row["normalized_value"])

            unique_vals_map.setdefault(display_val, []).append(row_id)

            cache_entry = normalized_vals_map.setdefault(
                normalized_val,
                {"ids": set(), "display": display_val},
            )
            cache_entry["ids"].add(row_id)
            if not cache_entry["display"]:
                cache_entry["display"] = display_val

        return {
            "unique_vals": list(unique_vals_map.keys()),
            "val_to_ids": unique_vals_map,
            "normalized_unique_vals": list(normalized_vals_map.keys()),
            "normalized_val_to_ids": {
                key: sorted(value["ids"])
                for key, value in normalized_vals_map.items()
            },
            "normalized_val_to_display": {
                key: value["display"]
                for key, value in normalized_vals_map.items()
            },
        }
    finally:
        conn.close()


def get_fuzzy_search_cache(table: str, field: str) -> dict:
    return _fuzzy_cache_data(table, field)


def clear_search_index_cache() -> None:
    _fuzzy_cache_data.cache_clear()
