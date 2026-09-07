# AI Reader Benchmark V4 — deterministic paper-06 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 31 |
| Scored Gold facts | 31 |
| TP | 24 |
| FP unsupported | 6 |
| FN | 7 |
| Standard-excluded source facts | 0 |
| Precision | 80.0% |
| Recall | 77.4% |
| F1 | 78.7% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 8 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 3.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: 6.
- Remaining missing launch-core facts: p06_g003, p06_g018, p06_g022, p06_g023, p06_g024, p06_g025, p06_g031.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
