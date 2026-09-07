# AI Reader Benchmark V4 — deterministic paper-10 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 49 |
| Scored Gold facts | 49 |
| TP | 46 |
| FP unsupported | 1 |
| FN | 3 |
| Standard-excluded source facts | 0 |
| Precision | 97.9% |
| Recall | 93.9% |
| F1 | 95.8% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 6 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 9.
- Non-penalizing quality diagnostics: 8.
- Remaining unsupported facts: 1.
- Remaining missing launch-core facts: p10_g029, p10_g043, p10_g044.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
