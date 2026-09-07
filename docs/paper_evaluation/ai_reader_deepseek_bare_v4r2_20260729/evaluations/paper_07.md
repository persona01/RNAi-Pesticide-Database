# AI Reader Benchmark V4 — deterministic paper-07 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 56 |
| Scored Gold facts | 52 |
| TP | 39 |
| FP unsupported | 0 |
| FN | 13 |
| Standard-excluded source facts | 4 |
| Precision | 100.0% |
| Recall | 75.0% |
| F1 | 85.7% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 10.
- Non-penalizing quality diagnostics: 0.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p07_g014, p07_g019, p07_g020, p07_g021, p07_g022, p07_g023, p07_g029, p07_g033, p07_g034, p07_g036, p07_g043, p07_g044, p07_g045.
- Standard-excluded source facts: p07_g003, p07_g004, p07_g055, p07_g056.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
