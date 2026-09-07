# AI Reader Benchmark V4 — deterministic paper-01 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 30 |
| Scored Gold facts | 29 |
| TP | 26 |
| FP unsupported | 4 |
| FN | 3 |
| Standard-excluded source facts | 1 |
| Precision | 86.7% |
| Recall | 89.7% |
| F1 | 88.1% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 4 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 6.
- Non-penalizing quality diagnostics: 5.
- Remaining unsupported facts: 4.
- Remaining missing launch-core facts: P01-G013, P01-G024, P01-G026.
- Standard-excluded source facts: P01-G030.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
