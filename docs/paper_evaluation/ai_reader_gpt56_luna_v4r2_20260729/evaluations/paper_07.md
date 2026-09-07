# AI Reader Benchmark V4 — deterministic paper-07 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 56 |
| Scored Gold facts | 52 |
| TP | 45 |
| FP unsupported | 2 |
| FN | 7 |
| Standard-excluded source facts | 4 |
| Precision | 95.7% |
| Recall | 86.5% |
| F1 | 90.9% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 6.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 2.
- Remaining missing launch-core facts: p07_g033, p07_g035, p07_g036, p07_g044, p07_g045, p07_g055, p07_g056.
- Standard-excluded source facts: p07_g013, p07_g015, p07_g016, p07_g017.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
