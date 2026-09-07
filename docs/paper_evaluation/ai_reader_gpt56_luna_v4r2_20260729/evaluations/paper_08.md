# AI Reader Benchmark V4 — deterministic paper-08 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 54 |
| Scored Gold facts | 50 |
| TP | 42 |
| FP unsupported | 1 |
| FN | 8 |
| Standard-excluded source facts | 4 |
| Precision | 97.7% |
| Recall | 84.0% |
| F1 | 90.3% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 9.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: 1.
- Remaining missing launch-core facts: p08_g006, p08_g024, p08_g027, p08_g031, p08_g032, p08_g033, p08_g048, p08_g053.
- Standard-excluded source facts: p08_g021, p08_g022, p08_g045, p08_g046.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
