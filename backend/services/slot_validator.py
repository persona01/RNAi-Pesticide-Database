# -*- coding: utf-8 -*-
"""Stage 7b: Slot-level validator with fuzzy-match correction.

Replaces the all-or-nothing PlanValidator.  Each field in the LLM
plan is validated independently; unfixable slots are dropped (not
the whole plan).
"""

from __future__ import annotations

import logging
from typing import Any

from config import VALID_TABLES
from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_gene_index,
    get_shared_schema_index,
    get_shared_value_index,
)
from .column_contract import resolve_logical_column, resolve_physical_column
from .filter_contract import canonicalize_filter, dedupe_filters
from .pipeline_context import PipelineContext

log = logging.getLogger(__name__)

_DEFAULT_TABLES = sorted(VALID_TABLES)

_VALID_TOOLS = {"sql_query", "open_table", "answer", "clarify"}
_TOOL_ALIASES = {
    "database_query": "sql_query",
    "navigate": "open_table",
}

_VALID_TASK_TYPES = {"count", "list", "distribution", "rank", "compare", "lookup", "explain"}

_VALID_OPERATORS = {"=", "!=", ">", "<", ">=", "<=", "LIKE", "NOT LIKE", "IN", "IS", "IS NOT", "BETWEEN"}

_VALID_AGG_FUNCTIONS = {"COUNT", "SUM", "AVG", "MIN", "MAX"}

_VALID_DIRECTIONS = {"ASC", "DESC"}

_EFFICIENCY_VALUES = {"High", "Medium", "Low", "N/A"}
_RNA_TYPE_VALUES = {"dsRNA", "siRNA", "hpRNA", "miRNA", "shRNA", "ds-siRNA"}

_CATEGORICAL_COLUMNS = {
    "Knockdown Efficiency", "RNAi Efficiency on Phenotype",
}


def _dedupe_filter_dicts(filters: list[dict]) -> list[dict]:
    return dedupe_filters(filters)


class SlotValidator:
    """Per-slot validation and fuzzy-match correction."""

    def __init__(
        self,
        schema_index=None,
        entity_index=None,
        gene_index=None,
        value_index=None,
    ):
        self.schema_index = schema_index or get_shared_schema_index()
        self.entity_index = entity_index or get_shared_entity_index()
        self.gene_index = gene_index or get_shared_gene_index()
        self.value_index = value_index or get_shared_value_index()

    def validate_and_fix(self, ctx: PipelineContext) -> None:
        """Validate ctx.llm_plan slot-by-slot, write ctx.validated_plan."""
        plan = ctx.llm_plan
        if not plan:
            ctx.slot_fixes.append({"slot": "plan", "error": "no_plan"})
            ctx.validated_plan = None
            return

        fixed = dict(plan)
        fixes: list[dict] = []

        # 1. tool
        tool = (fixed.get("tool") or "").strip()
        tool = _TOOL_ALIASES.get(tool, tool)
        if tool not in _VALID_TOOLS:
            fixes.append({"slot": "tool", "original": tool, "fixed": "sql_query"})
            tool = "sql_query"
        fixed["tool"] = tool

        # 2. task_type
        task_type = (fixed.get("task_type") or "list").strip().lower()
        if task_type.startswith("operation."):
            task_type = task_type.split(".", 1)[1]
        if task_type not in _VALID_TASK_TYPES:
            fixes.append({"slot": "task_type", "original": task_type, "fixed": "list"})
            task_type = "list"
        fixed["task_type"] = task_type

        # 3. tables
        raw_tables = fixed.get("tables") or []
        tables = [str(t).strip().lower() for t in raw_tables if str(t).strip().lower() in VALID_TABLES]
        if not tables:
            tables = list(ctx.retrieval.table_hints or _DEFAULT_TABLES)
            tables = [t for t in tables if t in VALID_TABLES] or list(_DEFAULT_TABLES)
            fixes.append({"slot": "tables", "original": raw_tables, "fixed": tables, "action": "fallback"})
        fixed["tables"] = tables

        # 3b. trusted filters - preserve bound slots as the source of truth
        trusted_filters = []
        if ctx.bound and getattr(ctx.bound, "filters", None):
            trusted_filters = [
                dict(item)
                for item in ctx.bound.filters
                if isinstance(item, dict)
            ]
        raw_filters = [dict(item) for item in (fixed.get("filters") or []) if isinstance(item, dict)]
        merged_filters = _dedupe_filter_dicts(trusted_filters + raw_filters)
        if trusted_filters and merged_filters != raw_filters:
            fixes.append({
                "slot": "filters",
                "action": "merged_trusted_filters",
                "trusted_count": len(trusted_filters),
                "original_count": len(raw_filters),
                "result_count": len(merged_filters),
            })

        # 4. filters - per-filter validation
        fixed_filters = []
        for f in merged_filters:
            resolved = self._fix_filter(f, fixed["tables"])
            if resolved:
                fixed_filters.append(resolved)
            else:
                fixes.append({"slot": "filter", "original": f, "action": "dropped"})
        fixed["filters"] = fixed_filters
        trusted_fixed = [
            resolved
            for item in trusted_filters
            for resolved in [self._fix_filter(item, fixed["tables"])]
            if resolved
        ]

        # 5. select
        fixed["select"] = self._fix_columns(fixed.get("select") or [], fixed["tables"])

        # 6. group_by
        fixed["group_by"] = self._fix_columns(fixed.get("group_by") or [], fixed["tables"])

        # 7. order_by
        # 8. aggregations
        fixed["aggregations"] = self._fix_aggregations(fixed.get("aggregations") or [])
        if fixed["aggregations"] and fixed["group_by"] and fixed.get("task_type") in {"count", "list", "lookup"}:
            fixes.append({"slot": "task_type", "original": fixed.get("task_type"), "fixed": "distribution"})
            fixed["task_type"] = "distribution"

        # 7. order_by
        fixed["order_by"] = self._fix_order_by(
            fixed.get("order_by") or [],
            fixed["tables"],
            task_type=fixed.get("task_type", ""),
            group_by=fixed.get("group_by") or [],
            aggregations=fixed["aggregations"],
        )

        # 9. limit
        limit = fixed.get("limit")
        if not isinstance(limit, int) or limit < 1:
            fixed["limit"] = 50

        # 10. distinct
        fixed["distinct"] = bool(fixed.get("distinct", False))

        # 11. metadata - preserve existing, inject bound_slots
        meta = dict(fixed.get("metadata") or {})
        if ctx.bound and hasattr(ctx.bound, "to_metadata"):
            meta["bound_slots"] = ctx.bound.to_metadata()
        if trusted_fixed:
            meta["trusted_filters"] = _dedupe_filter_dicts(trusted_fixed)
        fixed["metadata"] = meta

        # Pass through non-SQL fields
        for key in ("text", "message", "routes"):
            if key in plan and key not in fixed:
                fixed[key] = plan[key]

        ctx.validated_plan = fixed
        ctx.slot_fixes = fixes

        if fixes:
            log.info("[SlotValidator] %d fix(es) applied: %s",
                     len(fixes), [f.get("slot") for f in fixes])

    # Filter validation

    def _fix_filter(self, f: dict, tables: list[str]) -> dict | None:
        """Validate and fix a single filter.  Returns fixed dict or None."""
        if not isinstance(f, dict):
            return None

        col = str(f.get("column", "")).strip()
        val = f.get("value", "")
        op = str(f.get("operator", "=")).strip()

        if not col:
            return None

        # Normalize operator
        if op not in _VALID_OPERATORS:
            op = "="

        resolved = canonicalize_filter(
            {"column": col, "operator": op, "value": val},
            self.schema_index,
            tables,
            entity_index=self.entity_index,
            gene_index=self.gene_index,
        )
        if not resolved:
            log.debug("[SlotValidator] dropping filter: column '%s' not found", col)
            return None
        # Preserve provenance metadata
        for k in ("_confidence", "_source"):
            if k in f:
                resolved[k] = f[k]
        return resolved

    def _resolve_value(self, column: str, value: Any, tables: list[str]) -> Any:
        """Resolve a filter value to its canonical form."""
        if value is None:
            return None

        val_str = str(value).strip()
        if not val_str:
            return None

        # Species column - fuzzy match via entity_index
        if column == "Target Pest":
            matches = self.entity_index.search(val_str, top_k=1, entity_type="species")
            if matches and matches[0]["score"] >= 0.6:
                return matches[0]["canonical_name"]
            # Accept as-is if it looks like a valid species name
            return val_str if len(val_str) > 2 else None

        # Gene column - fuzzy match via gene_index
        if column == "Target Gene":
            matches = self.gene_index.search(val_str, top_k=1)
            if matches and matches[0]["score"] >= 0.6:
                return matches[0]["canonical_name"]
            return val_str if len(val_str) > 1 else None

        # Categorical efficiency - exact enum match
        if column in _CATEGORICAL_COLUMNS:
            val_lower = val_str.lower()
            for ev in _EFFICIENCY_VALUES:
                if val_lower == ev.lower():
                    return ev
            return None

        # RNA Type - exact enum match
        if column == "RNA Type":
            val_lower = val_str.lower()
            for rt in _RNA_TYPE_VALUES:
                if val_lower == rt.lower():
                    return rt
            return None

        # Generic value - pass through
        return val_str

    # Column list validation

    def _fix_columns(self, columns: list, tables: list[str]) -> list[str]:
        """Validate a list of column names."""
        fixed = []
        for col in columns:
            resolved = None
            for table in tables:
                resolved = resolve_physical_column(self.schema_index, table, str(col))
                if resolved:
                    break
            if not resolved:
                resolved = self.schema_index.resolve_column(str(col))
            if resolved:
                logical = resolve_logical_column(resolved)
                if logical not in fixed:
                    fixed.append(logical)
        return fixed

    def _fix_order_by(self, order_by: list, tables: list[str], *, task_type: str = "", group_by: list[str] | None = None, aggregations: list[dict] | None = None) -> list:
        """Validate order_by entries."""
        aggregation_aliases = [
            str(item.get("alias") or "").strip()
            for item in (aggregations or [])
            if isinstance(item, dict) and str(item.get("alias") or "").strip()
        ]
        if task_type in {"rank", "distribution"} and aggregation_aliases:
            for entry in order_by:
                if isinstance(entry, dict) and str(entry.get("column") or "").strip() in aggregation_aliases:
                    direction = str(entry.get("direction", "DESC")).strip().upper()
                    return [{"column": str(entry.get("column")).strip(), "direction": "ASC" if direction == "ASC" else "DESC"}]
            return [{"column": aggregation_aliases[0], "direction": "DESC"}]

        fixed = []
        for entry in order_by:
            if not isinstance(entry, dict):
                continue
            col = str(entry.get("column", "")).strip()
            direction = str(entry.get("direction", "ASC")).strip().upper()
            if direction not in _VALID_DIRECTIONS:
                direction = "ASC"
            resolved = None
            for table in tables:
                resolved = resolve_physical_column(self.schema_index, table, col)
                if resolved:
                    break
            if not resolved:
                resolved = self.schema_index.resolve_column(col)
            if resolved:
                fixed.append({"column": resolve_logical_column(resolved), "direction": direction})
        return fixed

    def _fix_aggregations(self, aggs: list) -> list:
        """Validate aggregation entries."""
        fixed = []
        for agg in aggs:
            if not isinstance(agg, dict):
                continue
            func = str(agg.get("function", "")).strip().upper()
            if func not in _VALID_AGG_FUNCTIONS:
                continue
            col = str(agg.get("column", "*")).strip()
            alias = str(agg.get("alias", "")).strip() or f"{func.lower()}_result"
            fixed.append({"function": func, "column": col, "alias": alias})
        return fixed
