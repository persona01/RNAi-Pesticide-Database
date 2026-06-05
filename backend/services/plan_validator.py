"""Validation boundary for LLM-produced structured plans and raw SQL.

Enforces that skeleton-locked fields are not overwritten by the LLM planner.
Validates canonicalization of entities, values, columns, and aggregations.
"""

from __future__ import annotations

import re

from config import VALID_TABLES
from .ai_indexes import EntityIndex, SchemaIndex, ValueIndex
from .ai_indexes.shared import get_shared_entity_index, get_shared_schema_index, get_shared_value_index
from .column_contract import resolve_logical_column, resolve_physical_column


class ValidationError(ValueError):
    pass


class PlanValidator:
    OPERATORS = {"=", "!=", ">", "<", ">=", "<=", "LIKE", "NOT LIKE", "IN", "IS", "IS NOT", "BETWEEN"}
    AGGREGATIONS = {"COUNT", "SUM", "AVG", "MIN", "MAX"}
    TOOLS = {"sql_query", "open_table", "answer", "clarify"}
    TOOL_ALIASES = {
        "database_query": "sql_query",
        "navigate": "open_table",
    }

    # Efficiency-related columns that must NOT be used with numeric aggregations
    CATEGORICAL_EFFICIENCY_COLUMNS = {
        "Knockdown Efficiency",
        "RNAi Efficiency on Phenotype",
    }

    def __init__(
        self,
        schema_index: SchemaIndex | None = None,
        entity_index: EntityIndex | None = None,
        value_index: ValueIndex | None = None,
    ):
        self.schema_index = schema_index or get_shared_schema_index()
        self.entity_index = entity_index or get_shared_entity_index()
        self.value_index = value_index or get_shared_value_index()

    def validate_and_fix_plan(self, plan: dict, skeleton_locked_fields: set | None = None) -> dict:
        """Validate and fix a plan dict.

        Args:
            plan: The plan dict from LLM or skeleton builder.
            skeleton_locked_fields: Set of field names that must NOT be
                overwritten (e.g. {"operation", "tables", "aggregations"}).
        """
        if not isinstance(plan, dict):
            raise ValidationError("Planner response is not an object.")
        fixed = dict(plan)

        # Preserve skeleton-locked fields
        skeleton_locked = skeleton_locked_fields or set()
        original_tool = fixed.get("tool")
        original_tables = list(fixed.get("tables") or [])
        original_aggregations = list(fixed.get("aggregations") or [])
        original_select = list(fixed.get("select") or [])
        original_group_by = list(fixed.get("group_by") or [])

        tool = (fixed.get("tool") or fixed.get("task_type") or "").strip()
        tool = self.TOOL_ALIASES.get(tool, tool)
        if tool:
            fixed["tool"] = tool
        fixed["tables"] = list(fixed.get("tables") or [])
        fixed["tables"] = [str(table).strip().lower() for table in fixed["tables"] if str(table).strip()]
        fixed["tables"] = [table for table in fixed["tables"] if table in VALID_TABLES]
        fixed["filters"] = list(fixed.get("filters") or [])
        fixed["select"] = list(fixed.get("select") or [])
        fixed["aggregations"] = list(fixed.get("aggregations") or [])
        fixed["group_by"] = list(fixed.get("group_by") or [])
        fixed["order_by"] = list(fixed.get("order_by") or [])
        fixed["limit"] = int(fixed.get("limit") or 50)

        # Restore skeleton-locked fields
        if "tables" in skeleton_locked and original_tables:
            fixed["tables"] = original_tables
        if "aggregations" in skeleton_locked and original_aggregations:
            fixed["aggregations"] = original_aggregations
        if "select" in skeleton_locked and original_select:
            fixed["select"] = original_select
        if "group_by" in skeleton_locked and original_group_by:
            fixed["group_by"] = original_group_by

        if fixed.get("tool") == "sql_query" and fixed.get("tables"):
            fixed = self._canonicalize_sql_plan(fixed)
        return fixed

    def _canonicalize_sql_plan(self, plan: dict) -> dict:
        tables = plan.get("tables") or []
        canonical_tables = [table for table in tables if table in VALID_TABLES]
        plan["tables"] = canonical_tables
        if not canonical_tables:
            return plan

        raw_select = list(plan.get("select", []))
        raw_group_by = list(plan.get("group_by", []))
        raw_filters = list(plan.get("filters", []))
        raw_aggregations = list(plan.get("aggregations", []))

        plan["select"] = self._canonicalize_columns(raw_select, canonical_tables)
        if raw_select and not plan["select"]:
            raise ValidationError(f"No valid select columns for tables: {', '.join(canonical_tables)}")

        plan["group_by"] = self._canonicalize_columns(raw_group_by, canonical_tables)
        if raw_group_by and not plan["group_by"]:
            raise ValidationError(f"No valid group_by columns for tables: {', '.join(canonical_tables)}")

        plan["order_by"] = self._canonicalize_order_by(plan.get("order_by", []), canonical_tables, plan.get("aggregations", []))
        plan["filters"] = self._canonicalize_filters(raw_filters, canonical_tables)
        if raw_filters and not plan["filters"]:
            raise ValidationError(f"No valid filter columns for tables: {', '.join(canonical_tables)}")

        plan["aggregations"] = self._canonicalize_aggregations(raw_aggregations, canonical_tables)
        if raw_aggregations and not plan["aggregations"]:
            raise ValidationError(f"No valid aggregation columns for tables: {', '.join(canonical_tables)}")

        return plan

    def _canonicalize_columns(self, columns: list, tables: list[str]) -> list[str]:
        canonical = []
        for column in columns:
            resolved = self._resolve_column_name(str(column), tables)
            if resolved and resolved not in canonical:
                canonical.append(resolved)
        return canonical

    def _canonicalize_order_by(self, order_by: list, tables: list[str], aggregations: list | None = None) -> list[dict]:
        canonical = []
        aggregation_aliases = {
            str(item.get("alias", "")).strip()
            for item in (aggregations or [])
            if isinstance(item, dict) and str(item.get("alias", "")).strip()
        }
        for item in order_by:
            if not isinstance(item, dict):
                continue
            raw_column = str(item.get("column", "")).strip()
            if raw_column in aggregation_aliases:
                resolved = raw_column
            else:
                resolved = self._resolve_column_name(raw_column, tables)
            if not resolved:
                resolved = raw_column
            canonical.append(
                {
                    "column": resolved,
                    "direction": "DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC",
                }
            )
        return canonical

    def _canonicalize_filters(self, filters: list, tables: list[str]) -> list[dict]:
        canonical = []
        for condition in filters:
            if not isinstance(condition, dict):
                continue
            column = self._resolve_column_name(str(condition.get("column", "")), tables)
            if not column:
                continue
            operator = str(condition.get("operator", "=")).upper()
            value = condition.get("value")
            table = self._table_for_column(column, tables)
            value = self._canonicalize_value(column, value, table)
            canonical.append({"column": column, "operator": operator, "value": value})
        return canonical

    def _canonicalize_aggregations(self, aggregations: list, tables: list[str]) -> list[dict]:
        canonical = []
        for aggregation in aggregations:
            if not isinstance(aggregation, dict):
                continue
            function = str(aggregation.get("function", "")).upper()
            column = aggregation.get("column", "*")
            alias = aggregation.get("alias")
            distinct_column = aggregation.get("distinct_column")
            if function not in self.AGGREGATIONS:
                continue
            if column and column != "*":
                column = self._resolve_column_name(str(column), tables) or column
            if distinct_column:
                distinct_column = self._resolve_column_name(str(distinct_column), tables) or distinct_column
            canonical.append(
                {
                    "function": function,
                    "column": column,
                    "alias": alias,
                    "distinct_column": distinct_column,
                }
            )
        return canonical

    def _resolve_column_name(self, column: str, tables: list[str]) -> str | None:
        if not column:
            return None
        for table in tables:
            physical = resolve_physical_column(self.schema_index, table, column)
            if physical:
                return resolve_logical_column(physical)
            resolved = self.schema_index.resolve_column(column, table=table)
            if resolved:
                return resolve_logical_column(resolved)
        return None

    def _table_for_column(self, column: str, tables: list[str]) -> str | None:
        for table in tables:
            if resolve_physical_column(self.schema_index, table, column):
                return table
        return None

    def _canonicalize_value(self, column: str, value, table: str | None):
        if value is None:
            return None
        if isinstance(value, list):
            return [self._canonicalize_value(column, item, table) for item in value]

        if column in {"Target Pest", "Target Gene", "Pest Order", "Virus", "Microbe", "Transgenic Plant"}:
            entity = self.entity_index.resolve(str(value), entity_type="species")
            if entity and entity.get("canonical_name"):
                return entity["canonical_name"]

        resolved = self.value_index.resolve(column, str(value), table=table)
        if resolved:
            return resolved["canonical_value"]
        return value

    def validate(self, plan: dict):
        tool = plan.get("tool") or plan.get("task_type")
        if tool not in self.TOOLS:
            raise ValidationError(f"Unsupported tool: {tool}")
        if tool == "answer" and plan.get("tables") and (plan.get("metadata") or {}).get("capability") == "concept_answer":
            raise ValidationError("Concept answer plans must not carry SQL tables.")
        if tool != "sql_query":
            return True, []

        tables = plan.get("tables") or []
        if not tables or any(table not in VALID_TABLES for table in tables):
            raise ValidationError("Plan contains invalid or missing tables.")
        permitted = self._permitted_columns(tables)
        aggregation_aliases = {
            str(item.get("alias", "")).strip()
            for item in plan.get("aggregations", [])
            if isinstance(item, dict) and str(item.get("alias", "")).strip()
        }

        for field in plan.get("select", []) + plan.get("group_by", []):
            if field not in permitted:
                raise ValidationError(f"Unknown column: {field}")
        for item in plan.get("order_by", []):
            if not isinstance(item, dict):
                continue
            column = item.get("column")
            if column not in permitted and column not in aggregation_aliases:
                raise ValidationError(f"Unknown order_by column: {column}")
        for condition in plan.get("filters", []):
            if condition.get("column") not in permitted:
                raise ValidationError(f"Unknown filter column: {condition.get('column')}")
            if str(condition.get("operator", "=")).upper() not in self.OPERATORS:
                raise ValidationError("Unsupported filter operator.")
            if condition.get("operator") in {"=", "!=", "LIKE"} and condition.get("column") in self.CATEGORICAL_EFFICIENCY_COLUMNS:
                canonical_values = {"High", "Medium", "Low", "N/A"}
                raw_value = condition.get("value")
                if isinstance(raw_value, list):
                    if not all(str(v) in canonical_values for v in raw_value):
                        raise ValidationError(f"Efficiency field '{condition.get('column')}' must use canonical values: {sorted(canonical_values)}")
                elif str(raw_value) not in canonical_values:
                    raise ValidationError(f"Efficiency field '{condition.get('column')}' must use canonical values: {sorted(canonical_values)}")
        self._validate_semantic_filters(plan)
        for aggregation in plan.get("aggregations", []):
            if str(aggregation.get("function", "")).upper() not in self.AGGREGATIONS:
                raise ValidationError("Unsupported aggregation.")
            column = aggregation.get("column")
            if column and column != "*" and column not in permitted:
                raise ValidationError(f"Unknown aggregation column: {column}")
            function = str(aggregation.get("function", "")).upper()
            # Block numeric aggregations on categorical efficiency columns
            if function in {"AVG", "SUM", "MIN", "MAX"}:
                if column in self.CATEGORICAL_EFFICIENCY_COLUMNS:
                    raise ValidationError(
                        f"Aggregation {function} is not allowed on categorical field '{column}'. "
                        "Use COUNT or filter by canonical values (High, Medium, Low, N/A) instead."
                    )
                resolved = self.schema_index.get_field(column, table=tables[0] if len(tables) == 1 else None)
                if not resolved and len(tables) > 1:
                    resolved = next((self.schema_index.get_field(column, table=table) for table in tables if self.schema_index.get_field(column, table=table)), None)
                if not resolved or resolved.data_type != "integer":
                    raise ValidationError(f"Aggregation {function} requires a numeric column.")
        return True, []

    def _permitted_columns(self, tables: list[str]) -> set[str]:
        permitted: set[str] = set()
        for table in tables:
            for column in self.schema_index.columns_for_table(table):
                permitted.add(column)
                permitted.add(resolve_logical_column(column))
        return permitted

    def _validate_semantic_filters(self, plan: dict) -> None:
        metadata = plan.get("metadata") or {}
        bound_slots = metadata.get("bound_slots") or {}
        slot_records = [
            item
            for item in bound_slots.get("slots", [])
            if isinstance(item, dict) and item.get("column")
        ]
        slot_keys = {
            (
                item.get("column"),
                str(item.get("operator", "=")).upper(),
                str(item.get("value")),
            )
            for item in slot_records
        }
        trusted_species = {
            item.get("canonical_name")
            for item in bound_slots.get("species", [])
            if isinstance(item, dict) and item.get("canonical_name")
        }
        efficiency_filters = [
            condition
            for condition in plan.get("filters", [])
            if condition.get("column") in self.CATEGORICAL_EFFICIENCY_COLUMNS
        ]
        if len({condition.get("column") for condition in efficiency_filters}) > 1:
            raise ValidationError("A single efficiency value must not bind multiple efficiency columns.")
        for condition in plan.get("filters", []):
            if slot_records:
                key = (
                    condition.get("column"),
                    str(condition.get("operator", "=")).upper(),
                    str(condition.get("value")),
                )
                if key not in slot_keys:
                    raise ValidationError("SQL filter is not backed by a trusted bound slot.")
            if condition.get("column") == "Target Pest" and trusted_species:
                if condition.get("value") not in trusted_species:
                    raise ValidationError("Target Pest filter is not backed by a trusted species slot.")
            if condition.get("column") == "Target Gene" and slot_records:
                matching = [
                    item for item in slot_records
                    if item.get("column") == "Target Gene" and str(item.get("value")) == str(condition.get("value"))
                ]
                if not matching:
                    raise ValidationError("Target Gene filter is not backed by a trusted gene slot.")

    def validate_sql_string(self, query: str):
        normalized = query.strip().rstrip(";")
        if not re.match(r"^(SELECT|WITH)\b", normalized, re.IGNORECASE):
            return False, "Only SELECT queries are allowed."
        if ";" in normalized or re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|COPY|TRUNCATE)\b", normalized, re.IGNORECASE):
            return False, "Only one read-only SQL statement is allowed."
        tables = re.findall(r'\b(?:FROM|JOIN)\s+"?([A-Za-z_][A-Za-z0-9_]*)"?', normalized, re.IGNORECASE)
        if any(table.lower() not in VALID_TABLES for table in tables):
            return False, "SQL references an unknown table."
        return True, None
