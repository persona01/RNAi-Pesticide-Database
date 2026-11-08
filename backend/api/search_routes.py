from __future__ import annotations

from flask import Blueprint, request, jsonify
from rapidfuzz import process, fuzz

from config import VALID_TABLES
from database import get_db
from search_index import (
    build_search_index_clause,
    get_fuzzy_search_cache,
    search_index_counts,
    search_index_ready,
    search_index_suggestions,
)
from search_text import normalize_search_text
from schema_service import get_table_columns
from services.data_exposure_policy import append_visible_row_filter, data_exposure_lock_enabled
from services.data_exposure_policy import safe_error_message
from sql_utils import build_select_clause, quote_identifier

search_bp = Blueprint('search', __name__)


def _index_not_ready():
    return jsonify({"error": "Search index is not ready", "code": "INDEX_NOT_READY"}), 503


def _search_fields(all_columns, column, default_fields):
    if column and column in all_columns:
        return [column]
    return [field for field in default_fields if field in all_columns]


def _visible_row_ids(conn, table):
    where_parts, params = [], []
    append_visible_row_filter(where_parts, params, table)
    if not where_parts:
        return None
    rows = conn.execute(
        f'SELECT {quote_identifier("row_id")} FROM {quote_identifier(table)} WHERE {" AND ".join(where_parts)}',
        params,
    ).fetchall()
    return {str(row["row_id"]) for row in rows}


def _locked_search_counts_and_suggestions(conn, table, all_columns, search_fields, q, column):
    where_parts, params = [], []
    search_clause, search_params = build_search_index_clause(table, all_columns, q, column)
    if search_clause:
        where_parts.append(search_clause)
        params.extend(search_params)
    append_visible_row_filter(where_parts, params, table)
    where_clause = f'WHERE {" AND ".join(where_parts)}' if where_parts else ''
    count = conn.execute(
        f'SELECT COUNT(*) AS cnt FROM {quote_identifier(table)} {where_clause}',
        params,
    ).fetchone()["cnt"]

    suggestions = set()
    if search_fields:
        select_clause = build_select_clause(["row_id", *search_fields])
        rows = conn.execute(
            f'SELECT {select_clause} FROM {quote_identifier(table)} {where_clause} LIMIT %s',
            params + [5],
        ).fetchall()
        for row in rows:
            for field in search_fields:
                value = row.get(field)
                if value not in (None, ""):
                    suggestions.add(str(value))
    return int(count), suggestions


@search_bp.route('/search', methods=['GET'])
def global_search():
    q = request.args.get('q', '').strip()
    column = request.args.get('column', '').strip()
    normalized_q = normalize_search_text(q)

    if not normalized_q:
        return jsonify({'counts': {}, 'suggestions': []})

    default_fields = ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID', 'Reference']
    conn = get_db()
    try:
        if not search_index_ready(conn):
            return _index_not_ready()
        counts = {}
        suggestions = set()
        schema = get_table_columns(conn)
        fields_by_table = {
            table: _search_fields(schema.get(table, []), column, default_fields)
            for table in VALID_TABLES
        }

        if data_exposure_lock_enabled():
            for table in VALID_TABLES:
                search_fields = fields_by_table[table]
                if not search_fields:
                    counts[table] = 0
                    continue
                counts[table], locked_suggestions = _locked_search_counts_and_suggestions(
                    conn, table, schema.get(table, []), search_fields, normalized_q, column
                )
                suggestions.update(locked_suggestions)
        else:
            # One count query per distinct field list instead of one per table.
            by_fields = {}
            for table in VALID_TABLES:
                search_fields = fields_by_table[table]
                if not search_fields:
                    counts[table] = 0
                    continue
                by_fields.setdefault(tuple(search_fields), []).append(table)
            for search_fields, tables in by_fields.items():
                for table, count in search_index_counts(conn, tables, list(search_fields), normalized_q).items():
                    counts[table] = count
            # Suggestions stay per table: a combined LIMIT would change which ones appear.
            for table in VALID_TABLES:
                search_fields = fields_by_table[table]
                if not search_fields:
                    continue
                for suggestion in search_index_suggestions(conn, [table], search_fields, normalized_q, limit=5):
                    suggestions.add(suggestion)

        fuzzy_threshold = 60
        for table in VALID_TABLES:
            search_fields = fields_by_table[table]
            if not search_fields:
                continue
            visible_ids = _visible_row_ids(conn, table)

            for field in search_fields:
                cache = get_fuzzy_search_cache(table, field)
                normalized_vals = cache["normalized_unique_vals"]
                normalized_val_to_ids = cache["normalized_val_to_ids"]
                if not normalized_vals:
                    continue

                matches = process.extract(
                    normalized_q,
                    normalized_vals,
                    scorer=fuzz.WRatio,
                    limit=5,
                    score_cutoff=fuzzy_threshold,
                )
                for match_val, score, idx in matches:
                    ids = {str(item) for item in normalized_val_to_ids.get(match_val, [])}
                    if visible_ids is not None and not ids.intersection(visible_ids):
                        continue
                    suggestions.add(cache["normalized_val_to_display"].get(match_val, match_val))

        return jsonify({"counts": counts, "suggestions": sorted(suggestions)[:10]})
    finally:
        conn.close()


@search_bp.route('/fuzzy-search', methods=['GET'])
def fuzzy_search():
    q = request.args.get('q', '').strip()
    table_filter = request.args.get('table', '').strip()
    column = request.args.get('column', '').strip()
    threshold = request.args.get('threshold', 60, type=int)
    normalized_q = normalize_search_text(q)

    if not normalized_q:
        return jsonify({'counts': {}, 'suggestions': [], 'matched_ids': {}})

    default_fields = ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID']
    tables_to_search = [table_filter] if table_filter and table_filter in VALID_TABLES else VALID_TABLES

    conn = get_db()
    try:
        if not search_index_ready(conn):
            return _index_not_ready()
        counts = {}
        suggestions = set()
        matched_ids = {}

        for table in tables_to_search:
            all_columns = get_table_columns(conn, table)
            search_fields = _search_fields(all_columns, column, default_fields)
            if not search_fields:
                counts[table] = 0
                matched_ids[table] = []
                continue

            table_matched_ids = set()
            visible_ids = _visible_row_ids(conn, table)
            for field in search_fields:
                cache = get_fuzzy_search_cache(table, field)
                normalized_vals = cache["normalized_unique_vals"]
                normalized_val_to_ids = cache["normalized_val_to_ids"]
                if not normalized_vals:
                    continue

                matches = process.extract(
                    normalized_q,
                    normalized_vals,
                    scorer=fuzz.WRatio,
                    limit=20,
                    score_cutoff=threshold,
                )
                for match_val, score, idx in matches:
                    ids = {str(item) for item in normalized_val_to_ids.get(match_val, [])}
                    if visible_ids is not None:
                        ids = ids.intersection(visible_ids)
                    if not ids:
                        continue
                    suggestions.add(cache["normalized_val_to_display"].get(match_val, match_val))
                    table_matched_ids.update(ids)

            counts[table] = len(table_matched_ids)
            matched_ids[table] = list(table_matched_ids)

        return jsonify(
            {
                "counts": counts,
                "suggestions": sorted(suggestions)[:15],
                "matched_ids": matched_ids,
            }
        )
    except Exception as e:
        return jsonify({"error": safe_error_message(e)}), 500
    finally:
        conn.close()


@search_bp.route('/highlight_sequence', methods=['POST'])
def highlight_sequence():
    data = request.json or {}
    rna_seq = data.get('rna_seq', '')
    mrna_seq = data.get('mrna_seq', '')

    if not rna_seq or not mrna_seq:
        return jsonify({"match_start": -1, "match_end": -1})

    def clean_for_search(seq):
        return seq.replace('\n', '').replace('\r', '').replace(' ', '').replace('U', 'T').replace('u', 't').upper()

    search_rna = clean_for_search(rna_seq)
    search_mrna = clean_for_search(mrna_seq)

    match_start_clean = search_mrna.find(search_rna)
    if match_start_clean == -1:
        return jsonify({"match_start": -1, "match_end": -1})

    orig_start = 0
    clean_idx = 0
    while clean_idx < match_start_clean and orig_start < len(mrna_seq):
        if mrna_seq[orig_start] not in [" ", "\n", "\r"]:
            clean_idx += 1
        orig_start += 1

    orig_end = orig_start
    match_len_clean = len(search_rna)
    clean_count = 0
    while clean_count < match_len_clean and orig_end < len(mrna_seq):
        if mrna_seq[orig_end] not in [" ", "\n", "\r"]:
            clean_count += 1
        orig_end += 1

    return jsonify(
        {
            "match_start": orig_start + 1,
            "match_end": orig_end,
        }
    )
