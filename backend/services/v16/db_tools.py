from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable

from .catalog import CONTEXT_FIELDS, EFFECT_FIELDS, V16EvidenceCatalog
from .contracts import (
    BaseParams, CompareCountParams, CompareDistributionParams, CountByFieldValueParams, EffectParams, PairParams,
    PresenceParams, RowsParams, ScopeFilter, SingleFieldParams, TextSearchParams,
)
from .effect_numeric import parse_effect
from .sql_templates import (
    CompiledFilters, all_field_pair_counts, count_all_by_value, count_non_empty, count_rows,
    distinct_values, select_rows_by_filters, select_text_field_matches,
)


class DatabaseTools:
    def __init__(self, catalog: V16EvidenceCatalog, query: Callable):
        self.catalog = catalog
        self.query = query

    def execute(self, tool: str, params, tables: tuple[str, ...]) -> dict:
        dispatch = {
            "rows_by_entity": self.rows,
            "rows_by_filters": self.rows,
            "text_field_search": self.text,
            "count_records": self.count,
            "count_by_field_value": self.count_by_field_value,
            "count_non_empty_field": self.non_empty,
            "count_distinct_values": self.distinct,
            "top_values": self.top_values,
            "value_distribution": self.value_distribution,
            "field_pair_counts": self.pairs,
            "field_presence_summary": self.presence,
            "compare_count_between_scopes": self.compare_count,
            "compare_distribution_between_scopes": self.compare_distribution,
            "effect_numeric_extract": self.effect,
        }
        return dispatch[tool](params, tables)

    def filters(self, scope, table: str) -> CompiledFilters:
        clauses, values = [], []
        operators = {"eq": "=", "ne": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}
        for item in scope:
            column = self.catalog.column(item.field_concept, table)
            if item.operator == "in":
                incoming = list(item.value if isinstance(item.value, list) else [item.value])
                clauses.append(f'"{column}" IN ({", ".join("?" for _ in incoming)})')
                values.extend(incoming)
            else:
                clauses.append(f'"{column}" {operators[item.operator]} ?')
                values.append(item.value)
        return CompiledFilters(f" WHERE {' AND '.join(clauses)}" if clauses else "", tuple(values))

    def rows(self, params: RowsParams, tables):
        rows_by_table = []
        requested = tuple(dict.fromkeys(("id", *params.field_concepts, *(item.field_concept for item in params.scope))))
        for table in tables:
            projections = tuple(
                (self.catalog.column(field, table), field)
                for field in requested if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table
            )
            sql, values = select_rows_by_filters(table, projections, self.filters(params.scope, table), params.limit)
            rows_by_table.append([
                {**row, "source_table": table}
                for row in self.query(sql, values)
            ])
        rows = self._round_robin(rows_by_table, params.limit)
        return {"rows": rows, "row_count": len(rows)}

    def text(self, params: TextSearchParams, tables):
        rows = []
        for table in tables:
            available = [field for field in CONTEXT_FIELDS if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table]
            projections = tuple((self.catalog.column(field, table), field) for field in available)
            matched = self.catalog.column(params.field_concept, table)
            sql, values = select_text_field_matches(
                table, projections, matched, self.filters(params.scope, table), params.query, params.limit
            )
            for row in self.query(sql, values):
                rows.append({
                    **row, "matched_text": row.get(params.field_concept), "matched_field": params.field_concept,
                    "source_table": table,
                })
        return {"rows": rows[:params.limit], "row_count": len(rows[:params.limit])}

    def count(self, params: BaseParams, tables):
        counts = []
        for table in tables:
            sql, values = count_rows(table, self.filters(params.scope, table))
            counts.append({"source_table": table, "count": int(self.query(sql, values)[0]["count"])})
        return {"counts": counts, "total": sum(item["count"] for item in counts)}

    def non_empty(self, params: SingleFieldParams, tables):
        total = 0
        for table in tables:
            sql, values = count_non_empty(table, self.catalog.column(params.field_concept, table), self.filters(params.scope, table))
            total += int(self.query(sql, values)[0]["count"])
        return {"field_concept": params.field_concept, "count": total}

    def distinct(self, params: SingleFieldParams, tables):
        values_seen = set()
        for table in tables:
            sql, values = distinct_values(
                table, self.catalog.column(params.field_concept, table), self.filters(params.scope, table)
            )
            values_seen.update(str(row["value"]) for row in self.query(sql, values))
        return {"field_concept": params.field_concept, "count": len(values_seen)}

    def _ranked_values(self, params: SingleFieldParams, tables, *, apply_limit=True):
        merged = defaultdict(int)
        for table in tables:
            sql, values = count_all_by_value(
                table, self.catalog.column(params.field_concept, table), self.filters(params.scope, table)
            )
            for row in self.query(sql, values):
                merged[str(row["value"])] += int(row["count"])
        ranked = [
            {"value": value, "count": count}
            for value, count in sorted(merged.items(), key=lambda item: (-item[1], item[0]))
        ]
        return ranked[:params.limit] if apply_limit else ranked

    def top_values(self, params: SingleFieldParams, tables):
        return {"field_concept": params.field_concept, "ranked_items": self._ranked_values(params, tables)}

    def count_by_field_value(self, params: CountByFieldValueParams, tables):
        scope = (*params.scope, {
            "field_concept": params.field_concept,
            "operator": "eq",
            "value": params.value,
        })
        normalized_scope = tuple(
            item if hasattr(item, "field_concept") else ScopeFilter.model_validate(item)
            for item in scope
        )
        total = 0
        for table in tables:
            sql, values = count_rows(table, self.filters(normalized_scope, table))
            total += int(self.query(sql, values)[0]["count"])
        return {"field_concept": params.field_concept, "value": params.value, "count": total}

    def value_distribution(self, params: SingleFieldParams, tables):
        ranked_all = self._ranked_values(params, tables, apply_limit=False)
        total = sum(item["count"] for item in ranked_all)
        ranked = ranked_all[:params.limit]
        return {
            "field_concept": params.field_concept,
            "distribution_items": [
                {**item, "share": (item["count"] / total if total else 0.0)}
                for item in ranked
            ],
        }

    def pairs(self, params: PairParams, tables):
        merged = defaultdict(int)
        left, right = params.field_concepts
        for table in tables:
            sql, values = all_field_pair_counts(
                table, self.catalog.column(left, table), self.catalog.column(right, table),
                self.filters(params.scope, table),
            )
            for row in self.query(sql, values):
                merged[(str(row["left_value"]), str(row["right_value"]))] += int(row["count"])
        ranked = sorted(merged.items(), key=lambda item: (-item[1], item[0]))
        return {
            "pairs": [
                {"left": key[0], "right": key[1], "count": value}
                for key, value in ranked[:params.limit]
            ]
        }

    @staticmethod
    def _round_robin(groups, limit):
        output = []
        index = 0
        while len(output) < limit:
            added = False
            for group in groups:
                if index < len(group):
                    output.append(group[index])
                    added = True
                    if len(output) >= limit:
                        break
            if not added:
                break
            index += 1
        return output

    def presence(self, params: PresenceParams, tables):
        return {"fields": [
            {"field_concept": field, "executed_tables": [table for table in tables if table in self.catalog.fields[field].columns_by_table]}
            for field in params.field_concepts
        ]}

    def compare_count(self, params: CompareCountParams, tables):
        return {"comparisons": [
            {"scope_index": index, **self.count(BaseParams(table_group=params.table_group, scope=scope, limit=params.limit), tables)}
            for index, scope in enumerate(params.scopes)
        ]}

    def compare_distribution(self, params: CompareDistributionParams, tables):
        return {"comparisons": [
            {"scope_index": index, **self.value_distribution(
                SingleFieldParams(table_group=params.table_group, scope=scope, limit=params.limit, field_concept=params.field_concept), tables
            )}
            for index, scope in enumerate(params.scopes)
        ]}

    def effect(self, params: EffectParams, tables):
        parsed, raw = [], []
        for table in tables:
            available_context = [field for field in CONTEXT_FIELDS if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table]
            for field in params.effect_fields:
                if field not in EFFECT_FIELDS or table not in self.catalog.fields[field].columns_by_table:
                    continue
                projections = tuple((self.catalog.column(item, table), item) for item in available_context)
                sql, values = select_rows_by_filters(table, projections, self.filters(params.scope, table), params.limit)
                for row in self.query(sql, values):
                    raw_text = str(row.get(field) or "").strip()
                    if raw_text.lower() in {"", "n/a", "na", "none", "unknown", "not available"}:
                        continue
                    match = parse_effect(raw_text)
                    record = {
                        **row,
                        "effect_field": field,
                        "source_table": table,
                        "raw_text": raw_text,
                        "has_numeric_token": bool(re.search(r"\d", raw_text)),
                    }
                    if match:
                        parsed.append({**record, **match})
                    else:
                        raw.append(record)
        return {
            "parse_request": params.model_dump(mode="json"),
            "effect_records": parsed[:params.limit],
            "raw_effect_records": raw[:params.limit],
            "records_examined": len(parsed) + len(raw),
            "unparsed_count": len(raw),
            "qualitative_without_number_count": len(raw),
        }
