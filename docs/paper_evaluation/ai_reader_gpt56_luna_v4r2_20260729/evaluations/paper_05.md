# AI Reader Benchmark V4 — deterministic paper-05 evaluation

The existing frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 21 |
| Scored Gold facts | 21 |
| TP | 19 |
| FP unsupported | 0 |
| FN | 2 |
| Standard-excluded source facts | 0 |
| Precision | 100.0% |
| Recall | 90.5% |
| F1 | 95.0% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 4.
- Non-penalizing quality diagnostics: 0.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p05_g018, p05_g019.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
