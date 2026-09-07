# AI Reader Benchmark V4 — deterministic paper-04 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 33 |
| Scored Gold facts | 33 |
| TP | 27 |
| FP unsupported | 6 |
| FN | 6 |
| Standard-excluded source facts | 0 |
| Precision | 81.8% |
| Recall | 81.8% |
| F1 | 81.8% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 6.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 6.
- Remaining missing launch-core facts: p04_g005, p04_g006, p04_g017, p04_g018, p04_g019, p04_g030.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
