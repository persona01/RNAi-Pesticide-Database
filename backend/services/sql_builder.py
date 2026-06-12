"""Deterministic PostgreSQL generation from validated plans."""

from __future__ import annotations

from .ai_indexes.schema_index import SchemaIndex
from .column_contract import ColumnProjection, projection_contract
from .contracts import CompiledQuery, ValidatedPlan


class SqlBuilder:
    def __init__(self, schema_index=None):
        self.schema_index = schema_index or SchemaIndex()

    def build(self, plan: ValidatedPlan) -> CompiledQuery:
        if not isinstance(plan, ValidatedPlan):
            raise TypeError("SqlBuilder.build requires a ValidatedPlan")

        subplan = plan.subplan
        tool = subplan.tool
        if tool not in {"data.query_records", "data.aggregate_records", "data.compare_records"}:
            raise ValueError(f"Unsupported SQL tool: {tool}")
        input_obj = subplan.input.model_dump(mode="python")

        columns = list(input_obj.get("select", []))
        if columns == ["*"]:
            columns = []
        aggregates = list(input_obj.get("aggregations", []))
        group_by = list(input_obj.get("group_by", []))
        order_by = list(input_obj.get("order_by", []))
        filters = list(input_obj.get("filters", []))
        tables = list(input_obj["tables"])
        distinct = bool(input_obj.get("distinct"))
        compare_contract = input_obj.get("compare_contract") or {}
        if aggregates and columns and not group_by:
            group_by = list(columns)

        params = []
        if compare_contract.get("cohorts") and compare_contract.get("compare_axis"):
            sql = self._build_compare_query(tables, columns or group_by, filters, compare_contract, params, aggregates, group_by, order_by)
            return self._compiled_query(plan, sql, params, tables, input_obj["limit"])

        multi_table = len(tables) > 1
        needs_union_wrap = multi_table and (aggregates or group_by or distinct)

        if needs_union_wrap:
            sql = self._build_wrapped_query(tables, columns, aggregates, group_by, order_by, filters, distinct, params)
        else:
            sql = self._build_flat_query(tables, columns, aggregates, group_by, order_by, filters, distinct, params)

        return self._compiled_query(plan, sql, params, tables, input_obj["limit"])

    @staticmethod
    def _compiled_query(plan: ValidatedPlan, sql: str, params: list, tables: list[str], limit: int) -> CompiledQuery:
        return CompiledQuery(
            contract_version=plan.contract_version,
            request_id=plan.request_id,
            source_plan_id=plan.subplan.subplan_id,
            sql=sql,
            params=tuple(params),
            tables=tuple(tables),
            applied_filter_fingerprints=plan.validation.trusted_filter_fingerprints,
            limit=limit,
        )

    def _build_flat_query(self, tables, columns, aggregates, group_by, order_by, filters, distinct, params):
        projected_columns = list(columns)
        if aggregates and group_by:
            projected_columns = list(group_by)
        select_items = self._build_select_items(projected_columns, aggregates)
        if not select_items and len(tables) > 1:
            select_items = self._default_multi_table_columns(tables)
        if not select_items:
            select_items = ["*"]

        selects = []
        multi_table = len(tables) > 1
        for table in tables:
            where = self._where_clause(filters, params, table=table, scope_tables=tables)
            projection = self._column_projection(table, columns, scope_tables=tables) if columns and not aggregates else list(select_items)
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
            valid_order_by = self._flat_order_by(order_by, projected_columns, aggregates, group_by)
            if valid_order_by:
                sql += " ORDER BY " + ", ".join(
                    f'"{item["column"]}" {"DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC"}'
                    for item in valid_order_by
                )
        return sql

    def _build_compare_query(self, tables, columns, filters, compare_contract, params, aggregates=None, group_by=None, order_by=None):
        cohorts = [item for item in list(compare_contract.get("cohorts") or []) if isinstance(item, dict)]
        shared_filters = [dict(item) for item in list(compare_contract.get("shared_constraints") or []) if isinstance(item, dict)]
        aggregates = list(aggregates or [])
        group_by = list(group_by or [])
        order_by = list(order_by or [])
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
                where = self._where_clause(cohort_filters, params, table=table, scope_tables=tables)
                escaped_label = cohort_label.replace("'", "''")
                if len(tables) > 1 and columns:
                    projection = [f"'{escaped_label}' AS \"__cohort__\""] + self._column_projection(table, columns, scope_tables=tables)
                else:
                    projection = [f"'{escaped_label}' AS \"__cohort__\""] + select_items
                selects.append(f'SELECT {", ".join(projection)} FROM {table}{where}')
        source_sql = " UNION ALL ".join(selects)
        if not aggregates:
            return source_sql

        outer_group_by = ["__cohort__"] + list(group_by or columns or [])
        outer_select = [f'"{column}"' for column in outer_group_by]
        for aggregation in aggregates:
            function = aggregation["function"].upper()
            column = aggregation.get("column", "*")
            distinct_column = aggregation.get("distinct_column")
            expression = self._aggregate_expression(function, column, distinct_column)
            alias = aggregation.get("alias") or self._aggregate_alias(function, column, distinct_column)
            outer_select.append(f'{expression} AS "{alias}"')
        sql = f"SELECT {', '.join(outer_select)} FROM ({source_sql}) AS source"
        sql += " GROUP BY " + ", ".join(f'"{column}"' for column in outer_group_by)
        if order_by:
            valid_order_by = self._outer_order_by(order_by, outer_select)
            if valid_order_by:
                sql += " ORDER BY " + ", ".join(
                    f'"{item["column"]}" {"DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC"}'
                    for item in valid_order_by
                )
        return sql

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
            where = self._where_clause(filters, params, table=table, scope_tables=tables)
            parts = []
            if multi_table:
                parts.append(f"'{table}' AS \"Source Table\"")
            if source_columns:
                parts.extend(self._column_projection(table, source_columns, scope_tables=tables))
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
            valid_order_by = self._outer_order_by(order_by, outer_select_items)
            if valid_order_by:
                sql += " ORDER BY " + ", ".join(
                    f'"{item["column"]}" {"DESC" if str(item.get("direction", "ASC")).upper() == "DESC" else "ASC"}'
                    for item in valid_order_by
                )
        return sql

    def _column_projection(self, table: str, columns: list[str], scope_tables: list[str] | None = None) -> list[str]:
        projection = []
        scope_tables = list(scope_tables or [table])
        for column in columns:
            item = self._column_projection_contract(table, column, scope_tables)
            if item.select_sql:
                projection.append(item.select_sql)
        return projection

    def _column_projection_contract(self, table: str | None, column: str, scope_tables: list[str] | None = None) -> ColumnProjection:
        return projection_contract(self.schema_index, table, column, scope_tables)

    def _outer_order_by(self, order_by, outer_select_items):
        output_names = set()
        for item in outer_select_items:
            text = str(item)
            if " AS " in text:
                output_names.add(text.rsplit(' AS "', 1)[-1].rstrip('"'))
            elif text.startswith('"') and text.endswith('"'):
                output_names.add(text.strip('"'))
        return [item for item in order_by if item.get("column") in output_names]

    def _flat_order_by(self, order_by, columns, aggregates, group_by):
        if not aggregates:
            return order_by
        aggregation_aliases = [
            item.get("alias") or self._aggregate_alias(item["function"].upper(), item.get("column", "*"), item.get("distinct_column"))
            for item in aggregates
            if isinstance(item, dict) and item.get("function")
        ]
        allowed = set(group_by or columns or []) | set(aggregation_aliases)
        valid = [item for item in order_by if item.get("column") in allowed]
        if valid:
            return valid
        if aggregation_aliases:
            return [{"column": aggregation_aliases[0], "direction": "DESC"}]
        return []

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
        if function == "COUNT" and isinstance(column, str) and column.upper().startswith("DISTINCT "):
            distinct_name = column.split(" ", 1)[1].strip()
            return f'COUNT(DISTINCT "{distinct_name}")'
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

    def _where_clause(self, filters, params, table: str | None = None, scope_tables: list[str] | None = None):
        clauses = []
        for condition in filters:
            contract = self._column_projection_contract(table, condition["column"], scope_tables)
            column = contract.filter_sql_name
            if table and column is None:
                return " WHERE FALSE"
            column = column or condition["column"]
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
