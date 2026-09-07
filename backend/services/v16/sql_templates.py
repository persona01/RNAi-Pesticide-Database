from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class CompiledFilters:
    sql: str = ""
    values: tuple[Any, ...] = ()


def escaped_contains_pattern(query: str) -> str:
    escaped = str(query).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


_TEXT_QUERY_STOPWORDS = frozenset({
    "a", "an", "and", "any", "data", "database", "evidence", "for", "from",
    "description", "descriptions", "entry", "entries", "in",
    "mention", "mentions", "of", "record", "records", "result", "results",
    "show", "the", "with",
})


def normalized_text_terms(query: str) -> tuple[str, ...]:
    """Return stable containment terms, independent of phrase order."""

    tokens = [
        token
        for token in re.findall(r"[A-Za-z0-9_%]+", str(query or ""))
        if token.casefold() not in _TEXT_QUERY_STOPWORDS
    ]
    unique = tuple(dict.fromkeys(_normalize_text_token(token) for token in tokens))
    if unique:
        return unique
    fallback = " ".join(re.findall(r"[A-Za-z0-9_%]+", str(query or "")))
    return (fallback,) if fallback else ()


def _normalize_text_token(token: str) -> str:
    value = token.casefold()
    if value.endswith("ied") and len(value) > 4:
        return f"{value[:-3]}y"
    if value.endswith("ed") and len(value) > 4:
        stem = value[:-2]
        return stem if stem.endswith("e") else f"{stem}e"
    return value


def text_contains_terms(value: Any, query: str) -> bool:
    haystack = str(value or "").casefold()
    terms = normalized_text_terms(query)
    return bool(terms) and all(term.casefold() in haystack for term in terms)


def _text_match_predicate(column: str, term_count: int) -> str:
    return "(" + " AND ".join(
        f"""CAST("{column}" AS TEXT) ILIKE ? ESCAPE '\\'"""
        for _ in range(term_count)
    ) + ")"


def select_rows_by_filters(
    table: str,
    projections: tuple[tuple[str, str], ...],
    filters: CompiledFilters,
    limit: int,
    offset: int = 0,
    order_column: str = "",
):
    columns = ", ".join(f'"{physical}" AS "{alias}"' for physical, alias in projections)
    order_sql = f' ORDER BY "{order_column}"' if order_column else ""
    return (
        f'SELECT {columns} FROM "{table}"{filters.sql}{order_sql} LIMIT ? OFFSET ?',
        (*filters.values, limit, offset),
    )


def select_text_field_matches(
    table: str,
    projections: tuple[tuple[str, str], ...],
    matched_columns: tuple[str, ...],
    filters: CompiledFilters,
    query: str,
    limit: int,
    offset: int = 0,
    order_column: str = "",
):
    columns = ", ".join(f'"{physical}" AS "{alias}"' for physical, alias in projections)
    joiner = " AND" if filters.sql else " WHERE"
    terms = normalized_text_terms(query)
    predicates = " OR ".join(
        _text_match_predicate(column, len(terms))
        for column in matched_columns
    )
    order_sql = f' ORDER BY "{order_column}"' if order_column else ""
    sql = (
        f'SELECT {columns} FROM "{table}"{filters.sql}{joiner} '
        f'({predicates}){order_sql} LIMIT ? OFFSET ?'
    )
    patterns = tuple(
        escaped_contains_pattern(term)
        for _ in matched_columns
        for term in terms
    )
    return sql, (*filters.values, *patterns, limit, offset)


def count_text_field_matches(
    table: str,
    matched_columns: tuple[str, ...],
    filters: CompiledFilters,
    query: str,
):
    joiner = " AND" if filters.sql else " WHERE"
    terms = normalized_text_terms(query)
    predicates = " OR ".join(
        _text_match_predicate(column, len(terms))
        for column in matched_columns
    )
    sql = (
        f'SELECT COUNT(*) AS count FROM "{table}"{filters.sql}{joiner} '
        f'({predicates})'
    )
    patterns = tuple(
        escaped_contains_pattern(term)
        for _ in matched_columns
        for term in terms
    )
    return sql, (*filters.values, *patterns)


def count_rows(table: str, filters: CompiledFilters):
    return f'SELECT COUNT(*) AS count FROM "{table}"{filters.sql}', filters.values


def count_non_empty(table: str, column: str, filters: CompiledFilters):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT COUNT(*) AS count FROM "{table}"{filters.sql}{joiner} '
        f'"{column}" IS NOT NULL AND CAST("{column}" AS TEXT) <> ?',
        (*filters.values, ""),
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


def all_field_tuple_counts(table: str, columns: tuple[str, ...], filters: CompiledFilters):
    aliases = [f'value_{index}' for index in range(len(columns))]
    select_parts = ", ".join(f'"{column}" AS "{alias}"' for column, alias in zip(columns, aliases))
    group_parts = ", ".join(f'"{column}"' for column in columns)
    return (
        f'SELECT {select_parts}, COUNT(*) AS count FROM "{table}"{filters.sql} GROUP BY {group_parts}',
        filters.values,
    )


def all_grouped_top_values(table: str, group: str, rank: str, filters: CompiledFilters):
    joiner = " AND" if filters.sql else " WHERE"
    return (
        f'SELECT "{group}" AS group_value, "{rank}" AS ranked_value, COUNT(*) AS count '
        f'FROM "{table}"{filters.sql}{joiner} '
        f'"{group}" IS NOT NULL AND "{rank}" IS NOT NULL '
        f'GROUP BY "{group}", "{rank}"',
        filters.values,
    )
