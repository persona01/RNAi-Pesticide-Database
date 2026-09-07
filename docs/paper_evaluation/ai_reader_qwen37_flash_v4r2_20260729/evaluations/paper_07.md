# AI Reader Benchmark V4 — deterministic paper-07 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 56 |
| Scored Gold facts | 56 |
| TP | 34 |
| FP unsupported | 4 |
| FN | 22 |
| Standard-excluded source facts | 0 |
| Precision | 89.5% |
| Recall | 60.7% |
| F1 | 72.3% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 7.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 4.
- Remaining missing launch-core facts: p07_g013, p07_g014, p07_g015, p07_g016, p07_g017, p07_g020, p07_g021, p07_g022, p07_g023, p07_g028, p07_g029, p07_g033, p07_g035, p07_g036, p07_g042, p07_g044, p07_g045, p07_g047, p07_g049, p07_g050, p07_g055, p07_g056.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
