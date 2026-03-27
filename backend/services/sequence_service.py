def smith_waterman(query, subject, match_score=2, mismatch_penalty=-0.5,
                   gap_open=-2, gap_extend=-1):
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
            diag = match_score if q[i - 1] == s[j - 1] else mismatch_penalty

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

    # 回溯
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
