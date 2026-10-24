from __future__ import annotations

from typing import Iterable, Sequence

from search_text import normalize_search_text

UNICODE_HYPHENS = "\u2010\u2011\u2012\u2013\u2014\u2212"


def quote_identifier(identifier: str) -> str:
    if identifier is None:
        raise ValueError("Identifier cannot be None")
    return '"' + str(identifier).replace('"', '""') + '"'


def quote_literal(value: str) -> str:
    """Return a safe single-quoted SQL literal."""
    if value is None:
        raise ValueError("Literal cannot be None")
    return "'" + str(value).replace("'", "''") + "'"


def _text_expr(column: str) -> str:
    return f'CAST({quote_identifier(column)} AS TEXT)'


def _normalized_text_expr(column: str) -> str:
    expr = _text_expr(column)
    expr = f"regexp_replace({expr}, '<[^>]+>', ' ', 'g')"
    expr = f"regexp_replace({expr}, '&[A-Za-z0-9#]+;', ' ', 'g')"
    expr = f"translate({expr}, '{UNICODE_HYPHENS}', '------')"
    expr = f"regexp_replace({expr}, '[-]+', ' ', 'g')"
    expr = f"regexp_replace({expr}, '[^[:alnum:][:space:]]+', ' ', 'g')"
    expr = f"regexp_replace({expr}, '[[:space:]]+', ' ', 'g')"
    return f"lower(btrim({expr}))"


def _build_search_clause_for_fields(fields: Sequence[str], q: str, row_id_column: str = 'row_id'):
    normalized_q = normalize_search_text(q)
    if not normalized_q:
        return '', []

    searchable_fields = [field for field in fields if field and field != row_id_column]
    if not searchable_fields:
        return '', []

    pattern = f'%{normalized_q}%'
    conditions = [
        f'{_normalized_text_expr(field)} LIKE %s'
        for field in searchable_fields
    ]
    return 'WHERE ' + ' OR '.join(conditions), [pattern] * len(conditions)


def build_search_clause(all_columns: Sequence[str], q: str, column: str, row_id_column: str = 'row_id'):
    if column and column in all_columns:
        return _build_search_clause_for_fields([column], q, row_id_column)
    return _build_search_clause_for_fields(all_columns, q, row_id_column)


def build_search_clause_for_fields(fields: Sequence[str], q: str, row_id_column: str = 'row_id'):
    return _build_search_clause_for_fields(fields, q, row_id_column)


def build_filter_clause(all_columns: Sequence[str], filters, row_id_column: str = 'row_id'):
    if not isinstance(filters, dict):
        return '', []

    clauses = []
    params: list[str] = []

    for column, values in filters.items():
        if column not in all_columns or column == row_id_column:
            continue

        if not isinstance(values, list):
            values = [values]

        cleaned_values = [
            str(value).strip()
            for value in values
            if value is not None and str(value).strip() != ''
        ]

        if not cleaned_values:
            continue

        placeholders = ', '.join(['%s'] * len(cleaned_values))
        clauses.append(f'{quote_identifier(column)} IN ({placeholders})')
        params.extend(cleaned_values)

    if not clauses:
        return '', []

    return ' AND '.join(f'({clause})' for clause in clauses), params


def build_order_clause(
    all_columns: Sequence[str],
    sort_by: str,
    sort_order: str = 'ASC',
    row_id_column: str = 'row_id',
    table_name: str = '',
):
    normalized_order = 'DESC' if str(sort_order).upper() == 'DESC' else 'ASC'
    if sort_by and sort_by in all_columns:
        if table_name == 'migs' and sort_by == 'ID':
            id_expr = _text_expr(sort_by)
            numeric_suffix_expr = f"NULLIF(substring({id_expr} from '[0-9]+$'), '')::integer"
            return (
                f'ORDER BY {numeric_suffix_expr} {normalized_order} NULLS LAST, '
                f'LOWER({id_expr}) {normalized_order}, {quote_identifier(row_id_column)} ASC'
            )
        return f'ORDER BY LOWER({_text_expr(sort_by)}) {normalized_order}, {quote_identifier(row_id_column)} ASC'
    return f'ORDER BY {quote_identifier(row_id_column)} ASC'


def build_select_clause(columns: Iterable[str]) -> str:
    return ', '.join(quote_identifier(column) for column in columns)
