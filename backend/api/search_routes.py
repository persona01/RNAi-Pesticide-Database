from __future__ import annotations

from flask import Blueprint, request, jsonify
from rapidfuzz import process, fuzz

from config import VALID_TABLES
from database import get_db
from search_index import (
    ensure_search_index_ready,
    get_fuzzy_search_cache,
    search_index_counts,
    search_index_suggestions,
)
from search_text import normalize_search_text
from schema_service import get_table_columns

search_bp = Blueprint('search', __name__)


def _search_fields(all_columns, column, default_fields):
    if column and column in all_columns:
        return [column]
    return [field for field in default_fields if field in all_columns]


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
        ensure_search_index_ready(conn)
        counts = {}
        suggestions = set()

        for table in VALID_TABLES:
            all_columns = get_table_columns(conn, table)
            search_fields = _search_fields(all_columns, column, default_fields)
            if not search_fields:
                counts[table] = 0
                continue

            counts[table] = search_index_counts(conn, [table], search_fields, normalized_q).get(table, 0)
            for suggestion in search_index_suggestions(conn, [table], search_fields, normalized_q, limit=5):
                suggestions.add(suggestion)

        fuzzy_threshold = 60
        for table in VALID_TABLES:
            all_columns = get_table_columns(conn, table)
            search_fields = _search_fields(all_columns, column, default_fields)
            if not search_fields:
                continue

            for field in search_fields:
                cache = get_fuzzy_search_cache(table, field)
                normalized_vals = cache["normalized_unique_vals"]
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
        ensure_search_index_ready(conn)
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
                    suggestions.add(cache["normalized_val_to_display"].get(match_val, match_val))
                    table_matched_ids.update(normalized_val_to_ids.get(match_val, []))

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
        return jsonify({"error": str(e)}), 500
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
