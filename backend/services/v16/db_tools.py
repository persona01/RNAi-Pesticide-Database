from __future__ import annotations

import re
from collections import defaultdict
from itertools import product
from typing import Callable

from .catalog import CONTEXT_FIELDS, EFFECT_FIELDS, V16EvidenceCatalog
from .contracts import (
    BaseParams, CompareCountParams, CompareDistributionParams, CountByFieldValueParams, EffectParams,
    GroupedTopValuesParams, PairParams, PresenceSummaryParams, RowsParams, ScopeFilter,
    SingleFieldParams, TextSearchParams, TupleParams,
)
from .effect_numeric import parse_effect
from .sql_templates import (
    CompiledFilters, all_field_pair_counts, all_field_tuple_counts, all_grouped_top_values, count_all_by_value,
    count_non_empty, count_rows, count_text_field_matches, distinct_values, select_rows_by_filters,
    select_text_field_matches, text_contains_terms,
)
from services.ai_indexes.shared import get_shared_gene_index
from services.data_exposure_policy import assistant_anti_exfil_enabled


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
            "grouped_top_values": self.grouped_top_values,
            "field_pair_counts": self.pairs,
            "field_presence_summary": self.presence,
            "field_tuple_counts": self.tuple_counts,
            "field_tuple_distribution": self.tuple_distribution,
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
            if (
                item.field_concept == "target_gene"
                and item.operator in {"eq", "ne", "in"}
                and item.value_match_mode != "exact_set"
            ):
                incoming = list(
                    item.value
                    if item.operator == "in" and isinstance(item.value, list)
                    else [item.value]
                )
                predicates = []
                predicate_values = []
                for value in incoming:
                    canonical_terms = self._canonical_gene_filter_terms(value)
                    if canonical_terms is None:
                        predicates.append(f'"{column}" = ?')
                        predicate_values.append(value)
                        continue
                    predicates.append(
                        "(" + " OR ".join(
                            f'LOWER("{column}") = LOWER(?)'
                            for _ in canonical_terms
                        ) + ")"
                    )
                    predicate_values.extend(canonical_terms)
                combined = f"({' OR '.join(predicates)})" if predicates else "(1 = 0)"
                clauses.append(f"NOT {combined}" if item.operator == "ne" else combined)
                values.extend(predicate_values)
                continue
            if item.operator == "in":
                incoming = list(
                    item.value
                    if isinstance(item.value, (list, tuple))
                    else [item.value]
                )
                if not incoming:
                    clauses.append("(1 = 0)")
                    continue
                clauses.append(f'"{column}" IN ({", ".join("?" for _ in incoming)})')
                values.extend(incoming)
            else:
                clauses.append(f'"{column}" {operators[item.operator]} ?')
                values.append(item.value)
        return CompiledFilters(f" WHERE {' AND '.join(clauses)}" if clauses else "", tuple(values))

    @staticmethod
    def _exact_canonical_gene_matches(value) -> tuple[dict, ...] | None:
        """Resolve a value only when exact lookup identifies one canonical gene."""

        index = get_shared_gene_index()
        matches = index.exact_search(
            str(value),
            top_k=max(1, len(index.records)),
        )
        canonical_names = tuple(dict.fromkeys(
            str(item["canonical_name"])
            for item in matches
            if item.get("canonical_name")
        ))
        if len(canonical_names) != 1:
            return None
        return tuple(matches)

    @staticmethod
    def _canonical_gene_filter_terms(value) -> tuple[str, ...] | None:
        """Return terms belonging to one exact GeneIndex canonical record only."""

        matches = DatabaseTools._exact_canonical_gene_matches(value)
        if matches is None:
            return None
        terms = []
        for item in matches:
            terms.extend((
                str(item["canonical_name"]),
                *(str(alias) for alias in item.get("aliases") or ()),
            ))
        return tuple(dict.fromkeys(term for term in terms if term))

    @staticmethod
    def _statistical_value(field_concept: str, value) -> tuple[str, str]:
        """Return a stable aggregation key and display value for a raw DB value."""

        return DatabaseTools._statistical_values(field_concept, value)[0]

    @staticmethod
    def _statistical_values(field_concept: str, value) -> tuple[tuple[str, str], ...]:
        """Normalize one raw value into one or more aggregation dimensions."""

        raw = str(value).strip()
        if field_concept == "gene_type":
            labels = tuple(dict.fromkeys(
                part.strip()
                for part in re.split(r"[,;]", raw)
                if part.strip()
            ))
            return tuple(
                (f"gene_type:{label.casefold()}", label)
                for label in labels
            ) or ((f"gene_type:{raw.casefold()}", raw),)
        if field_concept != "target_gene":
            return ((raw, raw),)
        matches = DatabaseTools._exact_canonical_gene_matches(raw)
        if matches is None:
            return ((f"raw:{raw}", raw),)
        canonical = str(matches[0]["canonical_name"])
        return ((f"canonical:{canonical}", canonical),)

    @staticmethod
    def _remember_display(labels: dict[str, str], key: str, value: str) -> None:
        current = labels.get(key)
        if current is None or (len(value), value.casefold(), value) < (
            len(current),
            current.casefold(),
            current,
        ):
            labels[key] = value

    def rows(self, params: RowsParams, tables):
        rows_by_table = []
        limit = min(params.limit, 5) if assistant_anti_exfil_enabled() else params.limit
        fetch_limit = params.offset + limit
        total_count = 0
        requested = tuple(dict.fromkeys(("id", *params.field_concepts, *(item.field_concept for item in params.scope))))
        for table in tables:
            filters = self.filters(params.scope, table)
            count_sql, count_values = count_rows(table, filters)
            count_result = self.query(count_sql, count_values)
            total_count += int(count_result[0]["count"]) if count_result else 0
            projections = tuple(
                (self.catalog.column(field, table), field)
                for field in requested if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table
            )
            sql, values = select_rows_by_filters(
                table,
                projections,
                filters,
                fetch_limit,
                order_column=self.catalog.column("id", table),
            )
            rows_by_table.append([
                {**row, "source_table": table}
                for row in self.query(sql, values)
            ])
        candidates = self._round_robin(rows_by_table, fetch_limit)
        rows = candidates[params.offset:params.offset + limit]
        returned_count = len(rows)
        has_more = params.offset + returned_count < total_count
        return {
            "rows": rows,
            "row_count": returned_count,
            "returned_count": returned_count,
            "total_count": total_count,
            "limit": limit,
            "offset": params.offset,
            "has_more": has_more,
            "is_truncated": has_more or params.offset > 0,
        }

    def text(self, params: TextSearchParams, tables):
        rows = []
        limit = min(params.limit, 5) if assistant_anti_exfil_enabled() else params.limit
        total_count = 0
        fetch_limit = params.offset + limit
        for table in tables:
            search_fields = tuple(
                field for field in params.search_fields
                if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table
            )
            if not search_fields:
                continue
            available = [
                field for field in dict.fromkeys((*CONTEXT_FIELDS, *search_fields))
                if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table
            ]
            projections = tuple((self.catalog.column(field, table), field) for field in available)
            matched_columns = tuple(self.catalog.column(field, table) for field in search_fields)
            count_sql, count_values = count_text_field_matches(
                table, matched_columns, self.filters(params.scope, table), params.query
            )
            total_count += int(self.query(count_sql, count_values)[0]["count"])
            sql, values = select_text_field_matches(
                table,
                projections,
                matched_columns,
                self.filters(params.scope, table),
                params.query,
                fetch_limit,
                order_column=self.catalog.column("id", table) if self.catalog.supports("id", params.table_group) else "",
            )
            for row in self.query(sql, values):
                matched_fields = [
                    field for field in search_fields
                    if text_contains_terms(row.get(field), params.query)
                ]
                if not matched_fields:
                    raise ValueError("text_match_origin_missing")
                primary = matched_fields[0]
                rows.append({
                    **row,
                    "matched_text": row.get(primary),
                    "matched_field": primary,
                    "matched_fields": matched_fields,
                    "matched_texts": {field: row.get(field) for field in matched_fields},
                    "source_table": table,
                })
        page = rows[params.offset:params.offset + limit]
        returned_count = len(page)
        has_more = params.offset + returned_count < total_count
        return {
            "rows": page,
            "row_count": returned_count,
            "returned_count": returned_count,
            "total_count": total_count,
            "limit": limit,
            "offset": params.offset,
            "has_more": has_more,
            "is_truncated": has_more or params.offset > 0,
        }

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
            for row in self.query(sql, values):
                values_seen.update(
                    key
                    for key, _display in self._statistical_values(
                        params.field_concept, row["value"]
                    )
                )
        return {"field_concept": params.field_concept, "count": len(values_seen)}

    def _ranked_values(self, params: SingleFieldParams, tables, *, apply_limit=True):
        merged = defaultdict(int)
        labels: dict[str, str] = {}
        for table in tables:
            sql, values = count_all_by_value(
                table, self.catalog.column(params.field_concept, table), self.filters(params.scope, table)
            )
            for row in self.query(sql, values):
                for key, display in self._statistical_values(
                    params.field_concept, row["value"]
                ):
                    self._remember_display(labels, key, display)
                    merged[key] += int(row["count"])
        ranked = [
            {"value": labels[key], "count": count}
            for key, count in sorted(
                merged.items(),
                key=lambda item: (-item[1], labels[item[0]].casefold(), labels[item[0]]),
            )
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

    def grouped_top_values(self, params: GroupedTopValuesParams, tables):
        groups = defaultdict(lambda: defaultdict(int))
        group_totals = defaultdict(int)
        group_labels: dict[str, str] = {}
        rank_labels: dict[str, str] = {}
        group_limit = min(params.group_limit, 5) if assistant_anti_exfil_enabled() else params.group_limit
        rank_limit = min(params.rank_limit, 5) if assistant_anti_exfil_enabled() else params.rank_limit
        for table in tables:
            sql, values = all_grouped_top_values(
                table,
                self.catalog.column(params.group_field_concept, table),
                self.catalog.column(params.rank_field_concept, table),
                self.filters(params.scope, table),
            )
            for row in self.query(sql, values):
                group_values = self._statistical_values(
                    params.group_field_concept, row["group_value"]
                )
                ranked_values = self._statistical_values(
                    params.rank_field_concept, row["ranked_value"]
                )
                for (group_value, group_display), (ranked_value, rank_display) in product(
                    group_values, ranked_values
                ):
                    self._remember_display(group_labels, group_value, group_display)
                    self._remember_display(rank_labels, ranked_value, rank_display)
                    count = int(row["count"])
                    groups[group_value][ranked_value] += count
                    group_totals[group_value] += count
        ranked_groups = []
        for group_value, group_total in sorted(
            group_totals.items(),
            key=lambda item: (-item[1], group_labels[item[0]].casefold(), group_labels[item[0]]),
        )[:group_limit]:
            ranked_items = [
                {"value": rank_labels[value], "count": count}
                for value, count in sorted(
                    groups[group_value].items(),
                    key=lambda item: (-item[1], rank_labels[item[0]].casefold(), rank_labels[item[0]]),
                )[:rank_limit]
            ]
            ranked_groups.append({
                "group_value": group_labels[group_value],
                "group_count": group_total,
                "ranked_items": ranked_items,
            })
        return {
            "group_field_concept": params.group_field_concept,
            "rank_field_concept": params.rank_field_concept,
            "grouped_ranked_items": ranked_groups,
        }

    def pairs(self, params: PairParams, tables):
        merged = defaultdict(int)
        labels: dict[tuple[str, str], tuple[str, str]] = {}
        left, right = params.field_concepts
        for table in tables:
            sql, values = all_field_pair_counts(
                table, self.catalog.column(left, table), self.catalog.column(right, table),
                self.filters(params.scope, table),
            )
            for row in self.query(sql, values):
                for (left_key, left_display), (right_key, right_display) in product(
                    self._statistical_values(left, row["left_value"]),
                    self._statistical_values(right, row["right_value"]),
                ):
                    key = (left_key, right_key)
                    current = labels.get(key)
                    candidate = (left_display, right_display)
                    if current is None or tuple(part.casefold() for part in candidate) < tuple(
                        part.casefold() for part in current
                    ):
                        labels[key] = candidate
                    merged[key] += int(row["count"])
        ranked = sorted(
            merged.items(),
            key=lambda item: (-item[1], tuple(part.casefold() for part in labels[item[0]])),
        )
        return {
            "pairs": [
                {"left": labels[key][0], "right": labels[key][1], "count": value}
                for key, value in ranked[:params.limit]
            ]
        }

    def tuple_counts(self, params: TupleParams, tables, *, apply_limit: bool = True):
        merged = defaultdict(int)
        labels: dict[tuple[str, ...], tuple[str, ...]] = {}
        field_concepts = tuple(params.field_concepts)
        for table in tables:
            columns = tuple(self.catalog.column(field, table) for field in field_concepts)
            sql, values = all_field_tuple_counts(table, columns, self.filters(params.scope, table))
            for row in self.query(sql, values):
                dimensions = tuple(
                    self._statistical_values(field, row[f"value_{index}"])
                    for index, field in enumerate(field_concepts)
                )
                for normalized in product(*dimensions):
                    key = tuple(item[0] for item in normalized)
                    candidate = tuple(item[1] for item in normalized)
                    current = labels.get(key)
                    if current is None or tuple(part.casefold() for part in candidate) < tuple(
                        part.casefold() for part in current
                    ):
                        labels[key] = candidate
                    merged[key] += int(row["count"])
        ranked = sorted(
            merged.items(),
            key=lambda item: (-item[1], tuple(part.casefold() for part in labels[item[0]])),
        )
        return {
            "field_concepts": field_concepts,
            "tuple_items": [
                {
                    "values": {
                        field_concepts[index]: labels[key][index]
                        for index in range(len(field_concepts))
                    },
                    "count": value,
                }
                for key, value in (ranked[:params.limit] if apply_limit else ranked)
            ],
        }

    def tuple_distribution(self, params: TupleParams, tables):
        ranked_all = self.tuple_counts(params, tables, apply_limit=False).get("tuple_items") or []
        total = sum(int(item.get("count") or 0) for item in ranked_all)
        limit = min(params.limit, 5) if assistant_anti_exfil_enabled() else params.limit
        return {
            "field_concepts": tuple(params.field_concepts),
            "tuple_items": [
                {
                    **item,
                    "share": (int(item.get("count") or 0) / total if total else 0.0),
                }
                for item in ranked_all[:limit]
            ],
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

    def presence(self, params: PresenceSummaryParams, tables):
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
        limit = min(params.limit, 5) if assistant_anti_exfil_enabled() else params.limit
        for table in tables:
            available_context = [field for field in CONTEXT_FIELDS if field in self.catalog.fields and table in self.catalog.fields[field].columns_by_table]
            for field in params.effect_fields:
                if field not in EFFECT_FIELDS or table not in self.catalog.fields[field].columns_by_table:
                    continue
                projections = tuple((self.catalog.column(item, table), item) for item in available_context)
                sql, values = select_rows_by_filters(table, projections, self.filters(params.scope, table), limit)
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
            "effect_records": parsed[:limit],
            "raw_effect_records": raw[:limit],
            "records_examined": len(parsed) + len(raw),
            "unparsed_count": len(raw),
            "qualitative_without_number_count": len(raw),
        }
