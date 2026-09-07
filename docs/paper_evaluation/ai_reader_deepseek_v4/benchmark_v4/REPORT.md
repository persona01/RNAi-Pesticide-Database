# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 19 |
| TP | 18 |
| FP unsupported | 3 |
| FN | 1 |
| Standard-excluded source facts | 1 |
| Precision | 85.7% |
| Recall | 94.7% |
| F1 | 90.0% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 1.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: 3.
- Remaining missing launch-core facts: p03_g016.
- Standard-excluded source facts: p03_g020.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
