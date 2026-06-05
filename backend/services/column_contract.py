"""Canonical logical/physical column contract for heterogeneous SQL tables."""

from __future__ import annotations

from dataclasses import dataclass


TABLE_COLUMN_ALIASES = {
    "vigs": {
        "Accession": "GenBank/Accession",
        "mRNA Sequence": "Target mRNA Sequence",
    },
    "higs": {
        "Target mRNA Sequence": "mRNA Sequence",
        "Transgenic Site": "Transgenic  Site",
    },
    "migs": {"Target mRNA Sequence": "mRNA Sequence"},
    "others": {"Target mRNA Sequence": "mRNA Sequence"},
    "sigs": {"Target mRNA Sequence": "mRNA Sequence"},
}


GLOBAL_LOGICAL_COLUMN_ALIASES = {
    "GenBank/Accession": "Accession",
    "Transgenic  Site": "Transgenic Site",
}


@dataclass(frozen=True)
class ColumnProjection:
    logical: str
    physical: str | None
    known_in_scope: bool

    @property
    def select_sql(self) -> str | None:
        if not self.known_in_scope:
            return None
        if self.physical == self.logical:
            return f'"{self.logical}"'
        if self.physical:
            return f'"{self.physical}" AS "{self.logical}"'
        return f'NULL AS "{self.logical}"'

    @property
    def filter_sql_name(self) -> str | None:
        return self.physical


def resolve_logical_column(physical_column: str) -> str:
    """Return the stable logical output name for unambiguous physical aliases."""
    column = str(physical_column or "").strip()
    return GLOBAL_LOGICAL_COLUMN_ALIASES.get(column, column)


def resolve_physical_column(schema_index, table: str | None, logical_column: str) -> str | None:
    """Resolve a logical column to a table-local physical column."""
    column = str(logical_column or "").strip()
    if not column:
        return None
    if not table:
        return column

    available = set(schema_index.columns_for_table(table))
    if column in available:
        return column

    alias = TABLE_COLUMN_ALIASES.get(table, {}).get(column)
    if alias in available:
        return alias
    return None


def known_in_scope(schema_index, logical_column: str, tables: list[str] | tuple[str, ...] | None) -> bool:
    """Return whether any scoped table can satisfy the logical column."""
    return any(resolve_physical_column(schema_index, table, logical_column) for table in list(tables or []))


def projection_contract(
    schema_index,
    table: str | None,
    logical_column: str,
    scope_tables: list[str] | tuple[str, ...] | None = None,
) -> ColumnProjection:
    """Describe how one logical column should be projected for one UNION branch."""
    column = str(logical_column or "").strip()
    scope = list(scope_tables or ([table] if table else []))
    physical = resolve_physical_column(schema_index, table, column)
    known = bool(physical) or known_in_scope(schema_index, column, scope)
    return ColumnProjection(logical=column, physical=physical, known_in_scope=known)
