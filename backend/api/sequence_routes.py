import math
from flask import Blueprint, request, jsonify
from config import VALID_TABLES
from database import get_db
from services.sequence_service import smith_waterman

sequence_bp = Blueprint('sequence', __name__)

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

    if not query or not databases:
        return jsonify({'error': 'Missing query sequence or databases'}), 400

    conn = get_db()
    try:
        results = []
        for table in databases:
            if table not in VALID_TABLES:
                continue

            cursor = conn.execute(f'PRAGMA table_info({table})')
            columns = [row['name'] for row in cursor.fetchall()]

            seq_col = 'RNA Sequence' if 'RNA Sequence' in columns else None
            id_col = 'ID' if 'ID' in columns else 'row_id'

            if not seq_col:
                continue

            cursor = conn.execute(
                f'SELECT row_id, "{id_col}" as seq_id, "{seq_col}" as sequence FROM {table} WHERE "{seq_col}" IS NOT NULL AND "{seq_col}" != ""'
            )

            def iter_rows(c):
                while True:
                    _rows = c.fetchmany(1000)
                    if not _rows: break
                    for _r in _rows: yield _r

            for row in iter_rows(cursor):
                subject = str(row['sequence']).strip()
                if not subject:
                    continue

                (score, aln_q, aln_s, midline,
                 q_start, q_end, s_start, s_end) = smith_waterman(
                    query, subject,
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

                evalue = len(query) * len(subject) * math.pow(2, -score)

                results.append({
                    'row_id': row['row_id'],
                    'id': row['seq_id'],
                    'sequence': subject,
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
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()
