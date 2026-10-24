from flask import Blueprint, request, jsonify
from database import get_db
from services.sequence_service import VALID_SEQUENCE_TARGETS, _normalize_sequence, search_sequences
from services.data_exposure_policy import safe_error_message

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
        results = search_sequences(
            conn, normalized_query, databases, match_score=match_score,
            mismatch_penalty=mismatch_penalty, gap_open=gap_open,
            gap_extend=gap_extend, results_count=results_count,
            sequence_target=sequence_target,
        )
        return jsonify({'data': results})
    except Exception as e:
        return jsonify({'error': safe_error_message(e)}), 500
    finally:
        conn.close()
