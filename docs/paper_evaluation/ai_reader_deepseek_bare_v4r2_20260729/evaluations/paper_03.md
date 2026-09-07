# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 19 |
| TP | 14 |
| FP unsupported | 0 |
| FN | 5 |
| Standard-excluded source facts | 1 |
| Precision | 100.0% |
| Recall | 73.7% |
| F1 | 84.8% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 4.
- Non-penalizing quality diagnostics: 1.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p03_g004, p03_g006, p03_g007, p03_g016, p03_g018.
- Standard-excluded source facts: p03_g020.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
