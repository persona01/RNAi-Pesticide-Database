from __future__ import annotations

import json
import logging
from pathlib import Path

from flask import Blueprint, jsonify, request

from config import VALID_TABLES
from database import get_db, get_table_columns, normalize_api_record, rows_to_dicts
from analytics import build_gc_len_heatmap_summary, build_gene_pest_heatmap_summary
from search_index import build_search_index_clause, search_index_ready
from schema_service import build_detail_sections, build_search_page_schema
from services.bounded_cache import BoundedLRUDict
from services.data_exposure_policy import append_visible_row_filter, clamp_page_size, cache_scope_suffix, safe_error_message
from services.facet_query import fetch_facets, select_facet_columns
from table_metadata import get_table_data_version
from sql_utils import build_filter_clause, build_order_clause, build_select_clause, quote_identifier

data_bp = Blueprint("data", __name__)
LOGGER = logging.getLogger(__name__)

_SCHEMA_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "config" / "schema_registry.json"
with _SCHEMA_REGISTRY_PATH.open("r", encoding="utf-8") as schema_file:
    _SCHEMA_REGISTRY = json.load(schema_file)

_VIRTUAL_DETAIL_FIELDS = {"Secondary Structure", "Structure Image"}
# Per-worker facet cache. Bounded: the key includes a client-chosen column list.
_FACET_CACHE = BoundedLRUDict(max_entries=128)


def _index_not_ready():
    return jsonify({"error": "Search index is not ready", "code": "INDEX_NOT_READY"}), 503


def _build_heatmap_light_select(all_columns):
    selected = [
        col
        for col in (
            "Gene Type",
            "Target Pest",
            "Pest Order",
            "GC Content",
            "RNA Length",
            "Knockdown Efficiency",
        )
        if col in all_columns
    ]
    return selected if selected else [col for col in all_columns if col != "row_id"]


def _build_table_select_columns(all_columns, requested_fields):
    if not requested_fields:
        return [col for col in all_columns if col != "row_id"]

    requested_set = {field for field in requested_fields if field and field != "row_id"}
    selected = [col for col in all_columns if col == "row_id" or col in requested_set]
    if selected:
        return selected

    return [col for col in all_columns if col != "row_id"]


@data_bp.route("/<table>", methods=["GET"])
def get_table_data(table):
    if table not in VALID_TABLES:
        return jsonify({"error": f"Invalid table: {table}"}), 400

    page = request.args.get("page", 1, type=int)
    per_page = clamp_page_size(request.args.get("per_page", 20, type=int))
    q = request.args.get("q", "").strip()
    column = request.args.get("column", "").strip()
    fields_raw = request.args.get("fields", "").strip()
    filters_raw = request.args.get("filters", "").strip()
    sort_by = request.args.get("sort_by", "").strip()
    sort_order = request.args.get("sort_order", "asc").strip().upper()

    try:
        filters = json.loads(filters_raw) if filters_raw else {}
    except json.JSONDecodeError:
        filters = {}

    requested_fields = [field.strip() for field in fields_raw.split(",") if field.strip()]

    if sort_order not in ["ASC", "DESC"]:
        sort_order = "ASC"

    conn = get_db()
    try:
        all_columns = get_table_columns(conn, table)
        if q and not search_index_ready(conn):
            return _index_not_ready()

        where_parts = []
        params = []

        search_clause, search_params = build_search_index_clause(table, all_columns, q, column)
        if search_clause:
            where_parts.append(search_clause)
            params.extend(search_params)

        filter_clause, filter_params = build_filter_clause(all_columns, filters)
        if filter_clause:
            where_parts.append(filter_clause)
            params.extend(filter_params)
        append_visible_row_filter(where_parts, params, table)

        where_clause = f'WHERE {" AND ".join(where_parts)}' if where_parts else ""
        count_sql = f"SELECT COUNT(*) AS cnt FROM {quote_identifier(table)} {where_clause}"
        total = conn.execute(count_sql, params).fetchone()["cnt"]

        order_clause = build_order_clause(all_columns, sort_by, sort_order, table_name=table)
        select_cols = _build_table_select_columns(all_columns, requested_fields)
        select_clause = build_select_clause(select_cols)

        offset = max(0, page - 1) * per_page
        data_sql = f"SELECT {select_clause} FROM {quote_identifier(table)} {where_clause} {order_clause} LIMIT %s OFFSET %s"
        rows = conn.execute(data_sql, params + [per_page, offset]).fetchall()
        result_page = page
        result_per_page = per_page

        return jsonify(
            {
                "data": rows_to_dicts(rows),
                "total": total,
                "page": result_page,
                "per_page": result_per_page,
            }
        )
    finally:
        conn.close()


@data_bp.route("/<table>/facets", methods=["GET"])
def get_table_facets(table):
    if table not in VALID_TABLES:
        return jsonify({"error": f"Invalid table: {table}"}), 400

    columns_param = request.args.get("columns", "").strip()
    requested_columns = [col.strip() for col in columns_param.split(",") if col.strip()]

    conn = get_db()
    try:
        all_columns = get_table_columns(conn, table)
        kept_columns, ignored_columns, truncated_columns = select_facet_columns(
            table, all_columns, requested_columns
        )
        if ignored_columns or truncated_columns:
            LOGGER.info(
                "facets_columns_filtered table=%s ignored=%s truncated=%s",
                table,
                ignored_columns,
                truncated_columns,
            )
        if not kept_columns:
            return jsonify({"data": {}})

        data_version = get_table_data_version(conn, table)
        cache_key = (table, data_version, cache_scope_suffix(), tuple(kept_columns))
        cached = _FACET_CACHE.get(cache_key)
        if cached is not None:
            return jsonify({"data": cached})

        facets = fetch_facets(conn, table, kept_columns)
        _FACET_CACHE[cache_key] = facets
        return jsonify({"data": facets})
    finally:
        conn.close()


@data_bp.route("/<table>/schema", methods=["GET"])
def get_table_schema(table):
    if table not in VALID_TABLES:
        return jsonify({"error": f"Invalid table: {table}"}), 400

    conn = get_db()
    try:
        columns = [row for row in get_table_columns(conn, table) if row != "row_id"]
        sections = build_detail_sections(table, columns)
        search_schema = build_search_page_schema(table, columns)
        return jsonify(
            {
                "table": table,
                "columns": columns,
                "sections": sections,
                **search_schema,
            }
        )
    finally:
        conn.close()


@data_bp.route("/<table>/heatmap_light", methods=["GET"])
def get_heatmap_light(table):
    if table not in VALID_TABLES:
        return jsonify({"error": f"Invalid table: {table}"}), 400

    q = request.args.get("q", "").strip()
    column = request.args.get("column", "").strip()
    filters_raw = request.args.get("filters", "").strip()

    try:
        filters = json.loads(filters_raw) if filters_raw else {}
    except json.JSONDecodeError:
        filters = {}

    conn = get_db()
    try:
        all_columns = get_table_columns(conn, table)
        if q and not search_index_ready(conn):
            return _index_not_ready()
        select_cols = [col for col in _build_heatmap_light_select(all_columns) if col in all_columns]
        if not select_cols:
            select_cols = [col for col in all_columns if col != "row_id"]
        select_clause = build_select_clause(select_cols)

        where_parts = []
        params = []

        search_clause, search_params = build_search_index_clause(table, all_columns, q, column)
        if search_clause:
            where_parts.append(search_clause)
            params.extend(search_params)

        filter_clause, filter_params = build_filter_clause(all_columns, filters)
        if filter_clause:
            where_parts.append(filter_clause)
            params.extend(filter_params)
        append_visible_row_filter(where_parts, params, table)

        where_clause = f'WHERE {" AND ".join(where_parts)}' if where_parts else ""
        data_sql = f"SELECT {select_clause} FROM {quote_identifier(table)} {where_clause}"
        rows = conn.execute(data_sql, params).fetchall()
        records = rows_to_dicts(rows)
        return jsonify(
            {
                **build_gene_pest_heatmap_summary(records),
                **build_gc_len_heatmap_summary(records),
            }
        )
    finally:
        conn.close()


@data_bp.route("/<table>/<int:row_id>", methods=["GET"])
def get_record(table, row_id):
    if table not in VALID_TABLES:
        return jsonify({"error": f"Invalid table: {table}"}), 400

    conn = get_db()
    try:
        where_parts = [f"{quote_identifier('row_id')} = %s"]
        params = [str(row_id)]
        append_visible_row_filter(where_parts, params, table)
        row = conn.execute(
            f"SELECT * FROM {quote_identifier(table)} WHERE {' AND '.join(where_parts)}",
            params,
        ).fetchone()

        if row is None:
            return jsonify({"error": "Record not found"}), 404

        return jsonify({"data": normalize_api_record(dict(row))})
    except Exception as exc:
        return jsonify({"error": safe_error_message(exc), "type": type(exc).__name__}), 500
    finally:
        conn.close()
