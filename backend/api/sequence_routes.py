import math
from flask import Blueprint, request, jsonify
from config import VALID_TABLES
from database import get_db
from services.sequence_service import smith_waterman
from services.data_exposure_policy import append_visible_row_filter, safe_error_message

sequence_bp = Blueprint('sequence', __name__)

SEQUENCE_COLUMN_CANDIDATES = {
    "rna_pesticide": (
        "RNA Pesticide sequence",
        "RNA Pesticide Sequence",
        "RNA Sequence",
        "dsRNA Sequence",
    ),
    "target_mrna": (
        "Target mRNA Sequence",
        "mRNA Sequence",
        "mRNA  Sequence",
    ),
}
VALID_SEQUENCE_TARGETS = {"rna_pesticide", "target_mrna", "both"}


def _normalize_sequence(value):
    return ''.join(str(value or '').split()).upper()


def _candidate_targets(target):
    if target == "both":
        return ("rna_pesticide", "target_mrna")
    return (target,)

@sequence_bp.route('/blastn', methods=['POST'])
def run_blastn():
    """使用 Smith-Waterman 局部比对算法进行序列搜索"""
    data = request.json or {}
    query = data.get('querySequence', '').strip()
    databases = data.get('selectedDatabases', [])
    match_score = data.get('matchScore', 2)
    mismatch_penalty = data.get('mismatchPenalty', -0.5)
    gap_open = data.get('gapOpenPenalty', -2)
    gap_extend = data.get('gapExtendPenalty', -1)
    results_count = data.get('resultsCount', 5)
    sequence_target = str(data.get('sequenceTarget', 'rna_pesticide')).strip().lower()

    if not query or not databases:
        return jsonify({'error': 'Missing query sequence or databases'}), 400
    if sequence_target not in VALID_SEQUENCE_TARGETS:
        return jsonify({'error': 'Invalid sequence target'}), 400

    normalized_query = _normalize_sequence(query)
    if not normalized_query:
        return jsonify({'error': 'Query sequence is empty after normalization'}), 400

    conn = get_db()
    try:
        results = []
        for table in databases:
            if table not in VALID_TABLES:
                continue

            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]
            id_col = 'ID' if 'ID' in columns else 'row_id'
            for target_key in _candidate_targets(sequence_target):
                seq_col = next(
                    (column for column in SEQUENCE_COLUMN_CANDIDATES[target_key] if column in columns),
                    None,
                )
                if not seq_col:
                    continue

                where_parts = [f'"{seq_col}" IS NOT NULL', f'"{seq_col}" != ""']
                params = []
                append_visible_row_filter(where_parts, params, table)
                cursor = conn.execute(
                    f'SELECT row_id, "{id_col}" as seq_id, "{seq_col}" as sequence '
                    f'FROM {table} WHERE {" AND ".join(where_parts)}',
                    params,
                )

                def iter_rows(c):
                    while True:
                        _rows = c.fetchmany(1000)
                        if not _rows:
                            break
                        for _r in _rows:
                            yield _r

                for row in iter_rows(cursor):
                    subject = _normalize_sequence(row['sequence'])
                    if not subject:
                        continue

                    (score, aln_q, aln_s, midline,
                     q_start, q_end, s_start, s_end) = smith_waterman(
                        normalized_query, subject,
                        match_score=match_score,
                        mismatch_penalty=mismatch_penalty,
                        gap_open=gap_open,
                        gap_extend=gap_extend
                    )

                    if score <= 0:
                        continue

                    aln_len = len(aln_q)
                    matches = midline.count('|')
                    gaps = aln_q.count('-') + aln_s.count('-')
                    identity = (matches / aln_len * 100) if aln_len > 0 else 0

                    evalue = len(normalized_query) * len(subject) * math.pow(2, -score)

                    results.append({
                        'row_id': row['row_id'],
                        'id': row['seq_id'],
                        'sequence': subject,
                        'sequence_field': seq_col,
                        'sequence_target': target_key,
                        'database': table,
                        'score': round(score, 1),
                        'identity': round(identity, 2),
                        'alignment_length': aln_len,
                        'matches': matches,
                        'gaps': gaps,
                        'query_start': q_start + 1,
                        'query_end': q_end,
                        'subject_start': s_start + 1,
                        'subject_end': s_end,
                        'query_align': aln_q,
                        'subject_align': aln_s,
                        'midline': midline,
                        'evalue': f"{evalue:.2e}"
                    })

        results.sort(key=lambda x: x['score'], reverse=True)

        return jsonify({'data': results[:results_count]})
    except Exception as e:
        return jsonify({'error': safe_error_message(e)}), 500
    finally:
        conn.close()
