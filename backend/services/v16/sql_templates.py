from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CompiledFilters:
    sql: str = ""
    values: tuple[Any, ...] = ()


def select_rows_by_filters(table: str, projections: tuple[tuple[str, str], ...], filters: CompiledFilters, limit: int):
    columns = ", ".join(f'"{physical}" AS "{alias}"' for physical, alias in projections)
    return f'SELECT {columns} FROM "{table}"{filters.sql} LIMIT ?', (*filters.values, limit)


def select_text_field_matches(
    table: str,
    projections: tuple[tuple[str, str], ...],
    matched_column: str,
    filters: CompiledFilters,
    query: str,
    limit: int,
):
    columns = ", ".join(f'"{physical}" AS "{alias}"' for physical, alias in projections)
    joiner = " AND" if filters.sql else " WHERE"
    sql = f'SELECT {columns} FROM "{table}"{filters.sql}{joiner} CAST("{matched_column}" AS TEXT) ILIKE ? LIMIT ?'
    return sql, (*filters.values, f"%{query}%", limit)


def count_rows(table: str, filters: CompiledFilters):
    return f'SELECT COUNT(*) AS count FROM "{table}"{filters.sql}', filters.values


def count_non_empty(table: str, column: str, filters: CompiledFilters):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT COUNT(*) AS count FROM "{table}"{filters.sql}{joiner} '
        f'"{column}" IS NOT NULL AND CAST("{column}" AS TEXT) <> ?',
        (*filters.values, ""),
    )


def count_distinct(table: str, column: str, filters: CompiledFilters):
    return f'SELECT COUNT(DISTINCT "{column}") AS count FROM "{table}"{filters.sql}', filters.values


def count_by_value(table: str, column: str, filters: CompiledFilters, limit: int):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT "{column}" AS value, COUNT(*) AS count FROM "{table}"{filters.sql}{joiner} '
        f'"{column}" IS NOT NULL GROUP BY "{column}" ORDER BY count DESC LIMIT ?',
        (*filters.values, limit),
    )


def count_all_by_value(table: str, column: str, filters: CompiledFilters):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT "{column}" AS value, COUNT(*) AS count FROM "{table}"{filters.sql}{joiner} '
        f'"{column}" IS NOT NULL GROUP BY "{column}"',
        filters.values,
    )


def distinct_values(table: str, column: str, filters: CompiledFilters):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT DISTINCT "{column}" AS value FROM "{table}"{filters.sql}{joiner} '
        f'"{column}" IS NOT NULL',
        filters.values,
    )


def field_pair_counts(table: str, left: str, right: str, filters: CompiledFilters, limit: int):
    return (
        f'SELECT "{left}" AS left_value, "{right}" AS right_value, COUNT(*) AS count '
        f'FROM "{table}"{filters.sql} GROUP BY "{left}", "{right}" ORDER BY count DESC LIMIT ?',
        (*filters.values, limit),
    )


def all_field_pair_counts(table: str, left: str, right: str, filters: CompiledFilters):
    return (
        f'SELECT "{left}" AS left_value, "{right}" AS right_value, COUNT(*) AS count '
        f'FROM "{table}"{filters.sql} GROUP BY "{left}", "{right}"',
        filters.values,
    )
