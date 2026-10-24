"""Facet (filter dropdown) queries.

Facets answer "which values can I filter on", so they are restricted to the
columns the search schema actually exposes as filters. Long free-text columns
(sequences, secondary structures) are never facet candidates: grouping them is
expensive and their value list is useless in a dropdown.
"""

from __future__ import annotations

from collections import defaultdict

from config import FACET_MAX_COLUMNS, FACET_VALUE_LIMIT
from schema_service import build_search_page_schema
from sql_utils import quote_identifier, quote_literal

FILTERABLE_TYPES = {"single", "multiple"}


def facet_columns(table: str, all_columns) -> list[str]:
    """Return the columns the search UI may offer as filters, in schema order."""
    columns = [column for column in all_columns if column != "row_id"]
    schema = build_search_page_schema(table, columns)
    result = []
    for column in schema.get("search_columns", []):
        filter_spec = column.get("filter") or {}
        if filter_spec.get("type") in FILTERABLE_TYPES:
            result.append(column["key"])
    return result


def select_facet_columns(table: str, all_columns, requested, *, max_columns: int | None = None):
    """Split a requested column list into (kept, ignored, truncated)."""
    allowed = set(facet_columns(table, all_columns))
    limit = FACET_MAX_COLUMNS if max_columns is None else max(0, int(max_columns))
    kept: list[str] = []
    ignored: list[str] = []
    for column in requested or []:
        if not column or column == "row_id":
            continue
        if column not in allowed:
            ignored.append(column)
            continue
        if column not in kept:
            kept.append(column)
    return kept[:limit], ignored, kept[limit:]


def build_facet_sql(table: str, columns, *, value_limit: int | None = None):
    """Build one statement returning every requested facet.

    Each branch is an independent aggregate, so a single round trip replaces one
    query per column while keeping the per-column ordering and value cap.
    """
    limit = FACET_VALUE_LIMIT if value_limit is None else max(1, int(value_limit))
    branches = []
    params: list = []
    for column in columns:
        identifier = quote_identifier(column)
        text_value = f'CAST({identifier} AS TEXT)'
        branches.append(
            "(SELECT "
            f"{quote_literal(column)} AS column_name, "
            f"{text_value} AS value, "
            "COUNT(*) AS count "
            f"FROM {quote_identifier(table)} "
            f"WHERE {identifier} IS NOT NULL "
            f"AND TRIM({text_value}) <> '' "
            f"GROUP BY {identifier} "
            "ORDER BY COUNT(*) DESC, 2 ASC "
            "LIMIT %s)"
        )
        params.append(limit)
    if not branches:
        return "", []
    return " UNION ALL ".join(branches), params


def fetch_facets(conn, table: str, columns, *, value_limit: int | None = None) -> dict:
    """Return ``{column: [{"value", "count"}, ...]}`` for the given columns."""
    if not columns:
        return {}
    sql, params = build_facet_sql(table, columns, value_limit=value_limit)
    if not sql:
        return {}
    buckets: dict[str, list[dict]] = defaultdict(list)
    for row in conn.execute(sql, params).fetchall():
        buckets[row["column_name"]].append({"value": row["value"], "count": int(row["count"])})
    return {column: buckets.get(column, []) for column in columns}
