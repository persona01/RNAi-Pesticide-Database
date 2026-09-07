# AI Reader Benchmark V4 — deterministic paper-08 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 54 |
| Scored Gold facts | 51 |
| TP | 37 |
| FP unsupported | 21 |
| FN | 14 |
| Standard-excluded source facts | 3 |
| Precision | 63.8% |
| Recall | 72.5% |
| F1 | 67.9% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 6.
- Non-penalizing quality diagnostics: 0.
- Remaining unsupported facts: 21.
- Remaining missing launch-core facts: p08_g002, p08_g005, p08_g017, p08_g018, p08_g019, p08_g020, p08_g023, p08_g024, p08_g027, p08_g029, p08_g031, p08_g033, p08_g045, p08_g048.
- Standard-excluded source facts: p08_g021, p08_g022, p08_g046.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
