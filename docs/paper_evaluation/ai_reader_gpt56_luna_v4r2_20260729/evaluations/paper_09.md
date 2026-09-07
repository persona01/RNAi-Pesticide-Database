# AI Reader Benchmark V4 — deterministic paper-09 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 20 |
| TP | 18 |
| FP unsupported | 2 |
| FN | 2 |
| Standard-excluded source facts | 0 |
| Precision | 90.0% |
| Recall | 90.0% |
| F1 | 90.0% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 6.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 2.
- Remaining missing launch-core facts: p09_g007, p09_g008.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
