# AI Reader Benchmark V4 — deterministic paper-06 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 31 |
| Scored Gold facts | 31 |
| TP | 30 |
| FP unsupported | 0 |
| FN | 1 |
| Standard-excluded source facts | 0 |
| Precision | 100.0% |
| Recall | 96.8% |
| F1 | 98.4% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 4.
- Non-penalizing quality diagnostics: 6.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p06_g003.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
