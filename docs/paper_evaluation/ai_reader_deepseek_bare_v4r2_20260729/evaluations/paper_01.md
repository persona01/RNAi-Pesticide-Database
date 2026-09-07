# AI Reader Benchmark V4 — deterministic paper-01 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 30 |
| Scored Gold facts | 29 |
| TP | 25 |
| FP unsupported | 0 |
| FN | 4 |
| Standard-excluded source facts | 1 |
| Precision | 100.0% |
| Recall | 86.2% |
| F1 | 92.6% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 16.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: P01-G004, P01-G006, P01-G007, P01-G029.
- Standard-excluded source facts: P01-G030.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
