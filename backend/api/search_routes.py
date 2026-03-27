from flask import Blueprint, request, jsonify
from rapidfuzz import process, fuzz
from config import VALID_TABLES
from database import get_db, get_fuzzy_cache

search_bp = Blueprint('search', __name__)

@search_bp.route('/search', methods=['GET'])
def global_search():
    """跨所有表搜索（先用 SQL LIKE, 若无结果则 RapidFuzz 兜底）"""
    q = request.args.get('q', '').strip()
    column = request.args.get('column', '').strip()

    if not q:
        return jsonify({'counts': {}, 'suggestions': []})

    default_fields = ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID', 'Reference']

    conn = get_db()
    try:
        counts = {}
        suggestions = set()

        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            all_columns = [row['name'] for row in cursor.fetchall() if row['name'] != 'row_id']

            if column and column in all_columns:
                search_fields = [column]
            else:
                search_fields = [f for f in default_fields if f in all_columns]

            if not search_fields:
                counts[table] = 0
                continue

            # 1. 精确搜索 (LIKE) -> 计入 counts
            conditions = [f'"{f}" LIKE ?' for f in search_fields]
            where = ' OR '.join(conditions)
            params = [f'%{q}%'] * len(conditions)

            count = conn.execute(
                f'SELECT COUNT(*) as cnt FROM {table} WHERE {where}', params
            ).fetchone()['cnt']
            counts[table] = count

            # 获取精确匹配的建议
            for field in search_fields:
                rows = conn.execute(
                    f'SELECT DISTINCT "{field}" FROM {table} WHERE "{field}" LIKE ? LIMIT 5',
                    [f'%{q}%']
                ).fetchall()
                for row in rows:
                    if row[0]:
                        suggestions.add(str(row[0]))

        # 2. 模糊搜索 (RapidFuzz) -> 仅计入 suggestions，不计入 counts
        fuzzy_threshold = 60
        for table in VALID_TABLES:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            all_columns = [row['name'] for row in cursor.fetchall() if row['name'] != 'row_id']

            if column and column in all_columns:
                search_fields = [column]
            else:
                search_fields = [f for f in default_fields if f in all_columns]

            if not search_fields:
                continue

            for field in search_fields:
                cache = get_fuzzy_cache(conn, table, field)
                unique_vals = cache['unique_vals']
                if not unique_vals:
                    continue

                matches = process.extract(q, unique_vals, scorer=fuzz.WRatio, limit=5, score_cutoff=fuzzy_threshold)
                for match_val, score, idx in matches:
                    suggestions.add(match_val)

        return jsonify({
            'counts': counts,
            'suggestions': sorted(suggestions)[:10]
        })
    finally:
        conn.close()

@search_bp.route('/fuzzy-search', methods=['GET'])
def fuzzy_search():
    """RapidFuzz 模糊搜索 API"""
    q = request.args.get('q', '').strip()
    table_filter = request.args.get('table', '').strip()
    column = request.args.get('column', '').strip()
    threshold = request.args.get('threshold', 60, type=int)

    if not q:
        return jsonify({'counts': {}, 'suggestions': [], 'matched_ids': {}})

    default_fields = ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID']
    tables_to_search = [table_filter] if table_filter and table_filter in VALID_TABLES else VALID_TABLES

    conn = get_db()
    try:
        counts = {}
        suggestions = set()
        matched_ids = {}

        for table in tables_to_search:
            cursor = conn.execute(f'PRAGMA table_info({table})')
            all_columns = [row['name'] for row in cursor.fetchall() if row['name'] != 'row_id']

            if column and column in all_columns:
                search_fields = [column]
            else:
                search_fields = [f for f in default_fields if f in all_columns]

            if not search_fields:
                counts[table] = 0
                matched_ids[table] = []
                continue

            table_matched_ids = set()

            for field in search_fields:
                cache = get_fuzzy_cache(conn, table, field)
                unique_vals = cache['unique_vals']
                val_to_ids = cache['val_to_ids']

                if not unique_vals:
                    continue

                matches = process.extract(q, unique_vals, scorer=fuzz.WRatio, limit=20, score_cutoff=threshold)

                for match_val, score, idx in matches:
                    suggestions.add(match_val)
                    table_matched_ids.update(val_to_ids[match_val])

            counts[table] = len(table_matched_ids)
            matched_ids[table] = list(table_matched_ids)

        return jsonify({
            'counts': counts,
            'suggestions': sorted(suggestions)[:15],
            'matched_ids': matched_ids
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@search_bp.route('/highlight_sequence', methods=['POST'])
def highlight_sequence():
    """高亮显示序列"""
    data = request.json
    rna_seq = data.get('rna_seq', '')
    mrna_seq = data.get('mrna_seq', '')
    
    if not rna_seq or not mrna_seq:
        return jsonify({"highlighted_sequence": mrna_seq, "match_start": -1, "match_end": -1})
        
    def clean_for_search(seq):
        return seq.replace('\n', '').replace('\r', '').replace(' ', '').replace('U', 'T').replace('u', 't').upper()
        
    search_rna = clean_for_search(rna_seq)
    search_mrna = clean_for_search(mrna_seq)

    match_start_clean = search_mrna.find(search_rna)
    
    if match_start_clean == -1:
        return jsonify({"highlighted_sequence": mrna_seq, "match_start": -1, "match_end": -1})
        
    orig_start = 0
    clean_idx = 0
    while clean_idx < match_start_clean and orig_start < len(mrna_seq):
        if mrna_seq[orig_start] not in [' ', '\n', '\r']:
            clean_idx += 1
        orig_start += 1
        
    orig_end = orig_start
    match_len_clean = len(search_rna)
    clean_count = 0
    while clean_count < match_len_clean and orig_end < len(mrna_seq):
        if mrna_seq[orig_end] not in [' ', '\n', '\r']:
            clean_count += 1
        orig_end += 1
        
    before = mrna_seq[:orig_start]
    match = mrna_seq[orig_start:orig_end]
    after = mrna_seq[orig_end:]
    
    highlighted = f'{before}<span id="highlighted-seq" style="color: red; font-weight: bold;">{match}</span>{after}'
    
    return jsonify({
        "highlighted_sequence": highlighted,
        "match_start": match_start_clean + 1,
        "match_end": match_start_clean + match_len_clean
    })
