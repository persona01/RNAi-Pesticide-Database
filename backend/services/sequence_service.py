"""Shared legacy search and bounded, forward-only report computations.

Report callers must resolve and authorize evidence before calling this module.
Services never own the caller's database connection or perform HTTP self-calls.
"""

import math
from collections.abc import Mapping
from copy import deepcopy

from config import VALID_TABLES
from services.data_exposure_policy import append_visible_row_filter


SEQUENCE_COLUMN_CANDIDATES = {
    'rna_pesticide': (
        'RNA Pesticide sequence', 'RNA Pesticide Sequence',
        'RNA Sequence', 'dsRNA Sequence',
    ),
    'target_mrna': ('Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'),
}
VALID_SEQUENCE_TARGETS = {'rna_pesticide', 'target_mrna', 'both'}

# Callers may lower these ceilings, but cannot disable or increase them.
MAX_QUERY_LENGTH = 2000
MAX_SUBJECT_LENGTH = 10000
MAX_CANDIDATES = 100
MAX_DP_CELLS = 2_000_000
MAX_ALIGNMENT_CELLS = 1_000_000
MAX_RAW_LENGTH = 80000


def _normalize_sequence(value):
    """Legacy normalization: whitespace/case only, including literal U/IUPAC."""
    return ''.join(str(value or '').split()).upper()


def _candidate_targets(target):
    return ('rna_pesticide', 'target_mrna') if target == 'both' else (target,)


def _iter_database_sequences(conn, databases, sequence_target, *, limit=None, rna_class=None):
    """Yield raw rows; bounded mode uses stable row order and a SQL row limit."""
    yielded = 0
    for table in databases:
        if table not in VALID_TABLES:
            continue
        columns = [row['name'] for row in conn.execute(f'PRAGMA table_info({table})').fetchall()]
        if rna_class is not None and 'RNA Type' not in columns:
            continue
        id_col = 'ID' if 'ID' in columns else 'row_id'
        for target_key in _candidate_targets(sequence_target):
            seq_col = next((c for c in SEQUENCE_COLUMN_CANDIDATES[target_key] if c in columns), None)
            if not seq_col:
                continue
            where_parts = [f'"{seq_col}" IS NOT NULL', f'"{seq_col}" != ""']
            params = []
            if rna_class is not None:
                where_parts.append('"RNA Type" = ?')
                params.append(rna_class)
            append_visible_row_filter(where_parts, params, table)
            suffix = ''
            if limit is not None:
                if yielded >= limit:
                    return
                suffix = ' ORDER BY row_id LIMIT ?'
                params.append(limit - yielded)
            cursor = conn.execute(
                f'SELECT row_id, "{id_col}" as seq_id, "{seq_col}" as sequence '
                f'FROM {table} WHERE {" AND ".join(where_parts)}{suffix}', params,
            )
            while True:
                rows = cursor.fetchmany(1000 if limit is None else min(1000, limit - yielded))
                if not rows:
                    break
                for row in rows:
                    yielded += 1
                    yield {
                        'row_id': row['row_id'], 'id': row['seq_id'],
                        'sequence': row['sequence'], 'sequence_field': seq_col,
                        'sequence_target': target_key, 'database': table,
                    }
                if limit is not None and yielded >= limit:
                    return


def _alignment_result(query, subject, parameters, *, affine_traceback=False):
    (score, aln_q, aln_s, midline, q_start, q_end, s_start, s_end) = smith_waterman(
        query, subject, **parameters, affine_traceback=affine_traceback,
    )
    if score <= 0:
        return None
    aln_len = len(aln_q)
    matches = midline.count('|')
    return {
        'score': score, 'identity': round(matches / aln_len * 100, 2),
        'alignment_length': aln_len, 'matches': matches,
        'gaps': aln_q.count('-') + aln_s.count('-'),
        'query_start': q_start + 1, 'query_end': q_end,
        'subject_start': s_start + 1, 'subject_end': s_end,
        'query_align': aln_q, 'subject_align': aln_s, 'midline': midline,
    }


def search_sequences(conn, query, databases, *, match_score=2, mismatch_penalty=-0.5,
                     gap_open=-2, gap_extend=-1, results_count=5,
                     sequence_target='rna_pesticide'):
    """Return the legacy /api/blastn list, including its uncalibrated evalue.

    Preserves literal-symbol scoring, traceback, rounded-score sorting and
    The caller closes conn.
    """
    query = _normalize_sequence(query)
    parameters = dict(match_score=match_score, mismatch_penalty=mismatch_penalty,
                      gap_open=gap_open, gap_extend=gap_extend)
    results = []
    for candidate in _iter_database_sequences(conn, databases, sequence_target):
        subject = _normalize_sequence(candidate['sequence'])
        if not subject:
            continue
        result = _alignment_result(query, subject, parameters)
        if result is None:
            continue
        evalue = len(query) * len(subject) * math.pow(2, -result['score'])
        result['score'] = round(result['score'], 1)
        results.append({**candidate, 'sequence': subject, **result, 'evalue': f'{evalue:.2e}'})
    results.sort(key=lambda result: result['score'], reverse=True)
    return results[:results_count]


def smith_waterman(query, subject, match_score=2, mismatch_penalty=-0.5,
                   gap_open=-2, gap_extend=-1, *, affine_traceback=False,
                   canonical_only=False):
    """
    Smith-Waterman 局部比对算法（带仿射 gap 罚分）

    返回:
        score, query_aln, subject_aln, midline,
        q_start, q_end, s_start, s_end
    """
    q = query.upper()
    s = subject.upper()
    m, n = len(q), len(s)

    if m == 0 or n == 0:
        return 0, '', '', '', 0, 0, 0, 0

    # 三层 DP 矩阵（仿射 gap）
    NEG_INF = float('-inf')
    H = [[0.0] * (n + 1) for _ in range(m + 1)]
    E = [[NEG_INF] * (n + 1) for _ in range(m + 1)]
    F = [[NEG_INF] * (n + 1) for _ in range(m + 1)]

    best_score = 0.0
    best_i, best_j = 0, 0

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            exact = q[i - 1] == s[j - 1] and (not canonical_only or q[i - 1] in 'ACGT')
            diag = match_score if exact else mismatch_penalty

            E[i][j] = max(H[i][j - 1] + gap_open + gap_extend,
                          E[i][j - 1] + gap_extend)

            F[i][j] = max(H[i - 1][j] + gap_open + gap_extend,
                          F[i - 1][j] + gap_extend)

            H[i][j] = max(0,
                          H[i - 1][j - 1] + diag,
                          E[i][j],
                          F[i][j])

            if H[i][j] > best_score:
                best_score = H[i][j]
                best_i, best_j = i, j

    if affine_traceback:
        return _affine_traceback(q, s, H, E, F, best_score, best_i, best_j,
                                 match_score, mismatch_penalty, gap_open, gap_extend,
                                 canonical_only)

    # Legacy API traceback is intentionally unchanged.
    aln_q, aln_s, mid = [], [], []
    i, j = best_i, best_j

    while i > 0 and j > 0 and H[i][j] > 0:
        diag = match_score if q[i - 1] == s[j - 1] else mismatch_penalty
        current = H[i][j]

        if current == H[i - 1][j - 1] + diag:
            aln_q.append(q[i - 1])
            aln_s.append(s[j - 1])
            mid.append('|' if q[i - 1] == s[j - 1] else '.')
            i -= 1
            j -= 1
        elif current == F[i][j]:
            aln_q.append(q[i - 1])
            aln_s.append('-')
            mid.append(' ')
            i -= 1
        else:
            aln_q.append('-')
            aln_s.append(s[j - 1])
            mid.append(' ')
            j -= 1

    aln_q.reverse()
    aln_s.reverse()
    mid.reverse()

    return (best_score,
            ''.join(aln_q), ''.join(aln_s), ''.join(mid),
            i, best_i, j, best_j)


def _affine_traceback(q, s, H, E, F, score, best_i, best_j,
                      match_score, mismatch_penalty, gap_open, gap_extend,
                      canonical_only=False):
    """Follow H/E/F states so gap extensions reproduce the DP score."""
    i, j, state = best_i, best_j, 'H'
    aln_q, aln_s, mid = [], [], []
    while i > 0 and j > 0:
        if state == 'H':
            if H[i][j] <= 0:
                break
            exact = q[i - 1] == s[j - 1] and (not canonical_only or q[i - 1] in 'ACGT')
            diag = match_score if exact else mismatch_penalty
            if H[i][j] == H[i - 1][j - 1] + diag:
                aln_q.append(q[i - 1])
                aln_s.append(s[j - 1])
                mid.append('|' if exact else '.')
                i, j = i - 1, j - 1
                continue
            state = 'F' if H[i][j] == F[i][j] else 'E'
        if state == 'F':
            state = 'H' if F[i][j] == H[i - 1][j] + gap_open + gap_extend else 'F'
            aln_q.append(q[i - 1])
            aln_s.append('-')
            mid.append(' ')
            i -= 1
        else:
            state = 'H' if E[i][j] == H[i][j - 1] + gap_open + gap_extend else 'E'
            aln_q.append('-')
            aln_s.append(s[j - 1])
            mid.append(' ')
            j -= 1
    return (score, ''.join(reversed(aln_q)), ''.join(reversed(aln_s)),
            ''.join(reversed(mid)), i, best_i, j, best_j)
