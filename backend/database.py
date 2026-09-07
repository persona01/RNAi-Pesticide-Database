"""PostgreSQL access layer with compatibility helpers for existing API routes."""

from __future__ import annotations

import atexit
import functools
import time
import html
import logging
import re
import threading
from collections.abc import Mapping
from typing import Any, Iterable

import psycopg
from psycopg.rows import tuple_row

try:
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - dependency is provided in deployment env
    ConnectionPool = None

from config import (
    POSTGRES_CONNECT_TIMEOUT,
    POSTGRES_DB,
    POSTGRES_DSN,
    POSTGRES_HOST,
    POSTGRES_LOCK_TIMEOUT_MS,
    POSTGRES_PASSWORD,
    POSTGRES_PORT,
    POSTGRES_POOL_MAX_SIZE,
    POSTGRES_POOL_MIN_SIZE,
    POSTGRES_POOL_TIMEOUT,
    POSTGRES_STATEMENT_TIMEOUT_MS,
    POSTGRES_USER,
    VALID_TABLES,
)

RNA_SEQUENCE_COLUMN = "RNA Pesticide sequence"
HTML_TAG_RE = re.compile(r"<[^>]+>")
PRAGMA_TABLE_INFO_RE = re.compile(
    r'^\s*PRAGMA\s+table_info\(\s*"?([A-Za-z_][A-Za-z0-9_]*)"?\s*\)\s*;?\s*$',
    re.IGNORECASE,
)

LOGGER = logging.getLogger(__name__)
_DB_POOL: Any | None = None
_DB_POOL_ERROR: Exception | None = None
_DB_POOL_LOCK = threading.Lock()


class CompatRow(Mapping):
    """Row wrapper supporting both sqlite-style indexes and mapping access."""

    def __init__(self, columns: list[str], values: Iterable[Any]):
        self._columns = columns
        self._values = tuple(values)
        self._mapping = dict(zip(columns, self._values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._mapping[key]

    def __iter__(self):
        return iter(self._columns)

    def __len__(self):
        return len(self._columns)

    def keys(self):
        return self._mapping.keys()


class CompatCursor:
    def __init__(self, cursor=None, rows: list[CompatRow] | None = None, description=None):
        self._cursor = cursor
        self._rows = rows
        self._offset = 0
        self.description = description if description is not None else getattr(cursor, "description", None)

    def _wrap(self, raw):
        if raw is None:
            return None
        columns = [item.name for item in self.description]
        return CompatRow(columns, raw)

    def fetchone(self):
        if self._rows is not None:
            if self._offset >= len(self._rows):
                return None
            row = self._rows[self._offset]
            self._offset += 1
            return row
        return self._wrap(self._cursor.fetchone())

    def fetchall(self):
        if self._rows is not None:
            rows = self._rows[self._offset:]
            self._offset = len(self._rows)
            return rows
        return [self._wrap(row) for row in self._cursor.fetchall()]

    def fetchmany(self, size=1):
        if self._rows is not None:
            rows = self._rows[self._offset:self._offset + size]
            self._offset += len(rows)
            return rows
        return [self._wrap(row) for row in self._cursor.fetchmany(size)]


def _build_conninfo() -> str:
    if POSTGRES_DSN:
        return POSTGRES_DSN
    return " ".join(
        [
            f"dbname={POSTGRES_DB}",
            f"user={POSTGRES_USER}",
            f"password={POSTGRES_PASSWORD}",
            f"host={POSTGRES_HOST}",
            f"port={POSTGRES_PORT}",
        ]
    )


def _build_connect_kwargs() -> dict[str, Any]:
    return {
        "row_factory": tuple_row,
        "connect_timeout": POSTGRES_CONNECT_TIMEOUT,
        "options": f"-c statement_timeout={POSTGRES_STATEMENT_TIMEOUT_MS} -c lock_timeout={POSTGRES_LOCK_TIMEOUT_MS}",
    }


def _build_pool():
    if ConnectionPool is None:
        raise RuntimeError("psycopg_pool is not installed. Install psycopg-pool to enable database pooling.")

    pool = ConnectionPool(
        _build_conninfo(),
        min_size=POSTGRES_POOL_MIN_SIZE,
        max_size=POSTGRES_POOL_MAX_SIZE,
        timeout=POSTGRES_POOL_TIMEOUT,
        kwargs=_build_connect_kwargs(),
        close_returns=True,
        open=False,
    )
    pool.open()
    return pool


def get_connection_pool():
    global _DB_POOL, _DB_POOL_ERROR
    if _DB_POOL is not None:
        return _DB_POOL
    if _DB_POOL_ERROR is not None:
        raise RuntimeError("Database connection pool unavailable.") from _DB_POOL_ERROR

    with _DB_POOL_LOCK:
        if _DB_POOL is not None:
            return _DB_POOL
        if _DB_POOL_ERROR is not None:
            raise RuntimeError("Database connection pool unavailable.") from _DB_POOL_ERROR

        try:
            _DB_POOL = _build_pool()
            LOGGER.info(
                "PostgreSQL connection pool initialized (min_size=%s, max_size=%s, timeout=%s)",
                POSTGRES_POOL_MIN_SIZE,
                POSTGRES_POOL_MAX_SIZE,
                POSTGRES_POOL_TIMEOUT,
            )
        except Exception as exc:
            _DB_POOL_ERROR = exc
            LOGGER.exception("Failed to initialize PostgreSQL connection pool")
            raise RuntimeError("Database connection pool unavailable.") from exc
        return _DB_POOL


def initialize_connection_pool():
    return get_connection_pool()


def close_connection_pool():
    global _DB_POOL
    with _DB_POOL_LOCK:
        if _DB_POOL is None:
            return
        try:
            _DB_POOL.close()
        except Exception:
            LOGGER.exception("Failed to close PostgreSQL connection pool")
        finally:
            _DB_POOL = None


atexit.register(close_connection_pool)


class DatabaseConnection:
    def __init__(self):
        self._pool_context = None
        self._conn = self._acquire_connection()
        self._closed = False

    def _ensure_open(self):
        if self._closed or self._conn is None:
            raise RuntimeError("Database connection already closed.")

    def _acquire_connection(self):
        pool = get_connection_pool()
        if hasattr(pool, "getconn"):
            return pool.getconn()
        self._pool_context = pool.connection()
        return self._pool_context.__enter__()

    def execute(self, query: str, params: Iterable[Any] | None = None):
        self._ensure_open()
        pragma = PRAGMA_TABLE_INFO_RE.match(query)
        if pragma:
            return self._table_info_cursor(pragma.group(1))

        sql = _translate_sql(query)
        cursor = self._conn.cursor()
        cursor.execute(sql, tuple(params or ()))
        return CompatCursor(cursor)

    def cursor(self):
        self._ensure_open()
        return self._conn.cursor()

    def commit(self):
        self._ensure_open()
        self._conn.commit()

    def rollback(self):
        self._ensure_open()
        self._conn.rollback()

    def close(self):
        if self._closed:
            return None
        self._closed = True
        try:
            if self._conn is not None:
                try:
                    self._conn.rollback()
                except Exception:
                    LOGGER.exception("Failed to rollback database connection before returning it to the pool")
            if self._pool_context is not None:
                return self._pool_context.__exit__(None, None, None)
            return self._conn.close()
        finally:
            self._conn = None

    def _table_info_cursor(self, table: str):
        self._ensure_open()
        cursor = self._conn.cursor()
        cursor.execute(
            """
            SELECT ordinal_position - 1 AS cid, column_name AS name,
                   data_type AS type, CASE WHEN is_nullable = 'NO' THEN 1 ELSE 0 END AS notnull,
                   column_default AS dflt_value, 0 AS pk
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table,),
        )
        columns = ["cid", "name", "type", "notnull", "dflt_value", "pk"]
        rows = [CompatRow(columns, row) for row in cursor.fetchall()]
        cursor.close()
        return CompatCursor(rows=rows, description=[])


def _translate_sql(query: str) -> str:
    sql = query.replace(" COLLATE NOCASE", "")
    sql = sql.replace('""', "''")
    sql = re.sub(r"\?", "%s", sql)
    sql = re.sub(
        r"INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT",
        "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


def normalize_reference_text(value):
    if value is None or not isinstance(value, str):
        return value
    normalized = html.unescape(value)
    normalized = HTML_TAG_RE.sub("", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def normalize_api_record(record):
    if not isinstance(record, dict):
        return record
    normalized = dict(record)
    if "Reference" in normalized:
        normalized["Reference"] = normalize_reference_text(normalized["Reference"])
    return normalized


def get_pooled_db() -> DatabaseConnection:
    return DatabaseConnection()


def get_db() -> DatabaseConnection:
    return get_pooled_db()


def get_timed_db():
    """Return (connection, timing_dict) for diagnostics."""
    import time as _time
    _t0 = _time.perf_counter()
    _conn = get_pooled_db()
    _acq_ms = round((_time.perf_counter() - _t0) * 1000, 2)
    return _conn, {"acq_ms": _acq_ms, "query_ms": 0.0}


@functools.lru_cache(maxsize=128)
def _get_table_columns(table: str) -> tuple[str, ...]:
    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table,),
        ).fetchall()
        return tuple(row["column_name"] for row in rows)
    finally:
        conn.close()


def get_table_columns(conn: DatabaseConnection | None = None, table: str | None = None):
    if table:
        if conn is None:
            return list(_get_table_columns(table))
        rows = conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table,),
        ).fetchall()
        return [row["column_name"] for row in rows]
    if conn is None:
        return {name: list(_get_table_columns(name)) for name in sorted(VALID_TABLES)}
    return {name: get_table_columns(conn, name) for name in sorted(VALID_TABLES)}


def rows_to_dicts(rows):
    result = []
    for row in rows:
        row_dict = normalize_api_record(dict(row))
        for key, value in row_dict.items():
            if value is None or value == "":
                row_dict[key] = "N/A"
        result.append(row_dict)
    return result


@functools.lru_cache(maxsize=128)
def _get_fuzzy_cache_data(table, field):
    conn = get_db()
    try:
        rows = conn.execute(
            f'SELECT row_id, "{field}" FROM {table} WHERE "{field}" IS NOT NULL AND "{field}" != %s',
            ("",),
        ).fetchall()
        unique_vals_map: dict[str, list[Any]] = {}
        for row in rows:
            value = str(row[1])
            unique_vals_map.setdefault(value, []).append(row[0])
        return {
            "unique_vals": list(unique_vals_map.keys()),
            "val_to_ids": unique_vals_map,
        }
    finally:
        conn.close()


def get_fuzzy_cache(conn, table, field):
    return _get_fuzzy_cache_data(table, field)
