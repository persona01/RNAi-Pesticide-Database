"""Deterministic PostgreSQL generation from validated plans."""

from __future__ import annotations

from copy import deepcopy

from .ai_indexes.schema_index import SchemaIndex


class SqlBuilder:
    def __init__(self, schema_index=None):
        self.schema_index = schema_index or SchemaIndex()

    def build(self, plan: dict):
        tables = list(plan["tables"])
        columns = list(plan.get("select", []))
        aggregates = list(plan.get("aggregations", []))
        group_by = list(plan.get("group_by", []))
        order_by = list(plan.get("order_by", []))
        filters = list(plan.get("filters", []))
        distinct = bool(plan.get("distinct"))
        compare_contract = (plan.get("metadata") or {}).get("compare_contract") or {}

        params = []
        if compare_contract.get("cohorts") and compare_contract.get("compare_axis"):
            sql = self._build_compare_query(tables, columns, filters, compare_contract, params)
            return sql, params

        multi_table = len(tables) > 1
        needs_union_wrap = multi_table and (aggregates or group_by or distinct)

        if needs_union_wrap:
            sql = self._build_wrapped_query(tables, columns, aggregates, group_by, order_by, filters, distinct, params)
        else:
            sql = self._build_flat_query(tables, columns, aggregates, group_by, order_by, filters, distinct, params)

        return sql, params

    def _build_flat_query(self, tables, columns, aggregates, group_by, order_by, filters, distinct, params):
        select_items = self._build_select_items(columns, aggregates)
        if not select_items and len(tables) > 1:
            select_items = self._default_multi_table_columns(tables)
        if not select_items:
            select_items = ["*"]

        selects = []
        multi_table = len(tables) > 1
        for table in tables:
            where = self._where_clause(filters, params)
            projection = list(select_items)
            if multi_table:
                projection.insert(0, f"'{table}' AS \"Source Table\"")
            clause = f'SELECT {", ".join(projection)} FROM {table}{where}'
            if distinct and not aggregates:
                clause = clause.replace("SELECT ", "SELECT DISTINCT ", 1)
            selects.append(clause)

        sql = " UNION ALL ".join(selects)
        if group_by and not aggregates:
            sql += " GROUP BY " + ", ".join(f'"{column}"' for column in group_by)
        elif group_by:
            sql += " GROUP BY " + ", ".join(f'"{column}"' for column in group_by)
        if order_by:
            sql += " ORDER BY " + ", ".join(
                f'"{item["column"]}" {"DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC"}'
                for item in order_by
            )
        return sql

    def _build_compare_query(self, tables, columns, filters, compare_contract, params):
        cohorts = [item for item in list(compare_contract.get("cohorts") or []) if isinstance(item, dict)]
        shared_filters = [dict(item) for item in list(compare_contract.get("shared_constraints") or []) if isinstance(item, dict)]
        select_items = self._build_select_items(columns, [])
        if not select_items:
            select_items = self._default_multi_table_columns(tables) if len(tables) > 1 else ["*"]

        selects = []
        for cohort in cohorts:
            cohort_label = str(cohort.get("label") or cohort.get("value") or "")
            cohort_filters = list(shared_filters or filters)
            for item in list(cohort.get("filters") or []):
                if isinstance(item, dict):
                    cohort_filters.append(dict(item))
            for table in tables:
                where = self._where_clause(cohort_filters, params)
                escaped_label = cohort_label.replace("'", "''")
                projection = [f"'{escaped_label}' AS \"__cohort__\""] + select_items
                selects.append(f'SELECT {", ".join(projection)} FROM {table}{where}')
        return " UNION ALL ".join(selects)

    def _default_multi_table_columns(self, tables: list[str]) -> list[str]:
        """Choose a stable shared projection when UNIONing heterogeneous tables."""
        if not tables:
            return []
        common = set(self.schema_index.columns_for_table(tables[0]))
        for table in tables[1:]:
            common &= set(self.schema_index.columns_for_table(table))
        if not common:
            return []

        preferred_order = [
            "ID",
            "Target Pest",
            "Target Gene",
            "RNA Type",
            "Knockdown Efficiency",
            "RNAi Efficiency on Phenotype",
            "Phenotype",
            "Phenotypic Result",
            "Reference",
        ]
        ordered = [column for column in preferred_order if column in common]
        ordered.extend(column for column in self.schema_index.columns_for_table(tables[0]) if column in common and column not in ordered)
        return [f'"{column}"' for column in ordered]

    def _build_wrapped_query(self, tables, columns, aggregates, group_by, order_by, filters, distinct, params):
        source_columns = self._source_columns(columns, aggregates, group_by, filters)
        source_selects = []
        multi_table = len(tables) > 1
        for table in tables:
            where = self._where_clause(filters, params)
            parts = []
            if multi_table:
                parts.append(f"'{table}' AS \"Source Table\"")
            if source_columns:
                parts.extend(f'"{column}"' for column in source_columns)
            else:
                parts.append("1")
            source_selects.append(f"SELECT {', '.join(parts)} FROM {table}{where}")

        source_sql = " UNION ALL ".join(source_selects)
        outer_select_items = []
        if group_by:
            outer_select_items.extend(f'"{column}"' for column in group_by)
        else:
            outer_select_items.extend(f'"{column}"' for column in columns if column)
        for aggregation in aggregates:
            function = aggregation["function"].upper()
            column = aggregation.get("column", "*")
            distinct_column = aggregation.get("distinct_column")
            expression = self._aggregate_expression(function, column, distinct_column)
            alias = aggregation.get("alias") or self._aggregate_alias(function, column, distinct_column)
            outer_select_items.append(f'{expression} AS "{alias}"')

        if not outer_select_items:
            outer_select_items = ["*"]

        sql = f"SELECT {', '.join(outer_select_items)} FROM ({source_sql}) AS source"
        if group_by:
            sql += " GROUP BY " + ", ".join(f'"{column}"' for column in group_by)
        elif distinct and not aggregates:
            sql = sql.replace("SELECT ", "SELECT DISTINCT ", 1)

        if order_by:
            sql += " ORDER BY " + ", ".join(
                f'"{item["column"]}" {"DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC"}'
                for item in order_by
            )
        return sql

    def _build_select_items(self, columns, aggregates):
        select_items = [f'"{column}"' for column in columns]
        for aggregation in aggregates:
            function = aggregation["function"].upper()
            column = aggregation.get("column", "*")
            distinct_column = aggregation.get("distinct_column")
            expression = self._aggregate_expression(function, column, distinct_column)
            alias = aggregation.get("alias") or self._aggregate_alias(function, column, distinct_column)
            select_items.append(f'{expression} AS "{alias}"')
        return select_items

    def _aggregate_expression(self, function, column, distinct_column=None):
        if function == "COUNT" and distinct_column:
            return f'COUNT(DISTINCT "{distinct_column}")'
        if function == "COUNT" and column == "*":
            return "COUNT(*)"
        expression = "*" if column == "*" else f'"{column}"'
        return f"{function}({expression})"

    def _aggregate_alias(self, function, column, distinct_column=None):
        if distinct_column:
            suffix = distinct_column.lower().replace(" ", "_")
        else:
            suffix = str(column).lower().replace(" ", "_")
        return f"{function.lower()}_{suffix}"

    def _source_columns(self, columns, aggregates, group_by, filters):
        required = []
        for column in columns + group_by:
            if column and column != "*" and column not in required:
                required.append(column)
        for condition in filters:
            column = condition.get("column")
            if column and column != "*" and column not in required:
                required.append(column)
        for aggregation in aggregates:
            column = aggregation.get("column")
            if column and column != "*" and column not in required:
                required.append(column)
            distinct_column = aggregation.get("distinct_column")
            if distinct_column and distinct_column not in required:
                required.append(distinct_column)
        return required

    def _where_clause(self, filters, params):
        clauses = []
        for condition in filters:
            column = condition["column"]
            operator = str(condition.get("operator", "=")).upper()
            value = condition.get("value")
            if operator == "IN":
                values = list(value if isinstance(value, list) else [value])
                clauses.append(f'"{column}" IN ({", ".join(["%s"] * len(values))})')
                params.extend(values)
            elif operator == "BETWEEN":
                values = list(value or [])
                clauses.append(f'"{column}" BETWEEN %s AND %s')
                params.extend(values[:2])
            elif operator in {"IS", "IS NOT"} and value is None:
                clauses.append(f'"{column}" {operator} NULL')
            else:
                clauses.append(f'"{column}" {operator} %s')
                params.append(value)
        return (" WHERE " + " AND ".join(clauses)) if clauses else ""
