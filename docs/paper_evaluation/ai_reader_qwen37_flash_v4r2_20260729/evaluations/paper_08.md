# AI Reader Benchmark V4 — deterministic paper-08 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 54 |
| Scored Gold facts | 52 |
| TP | 44 |
| FP unsupported | 12 |
| FN | 8 |
| Standard-excluded source facts | 2 |
| Precision | 78.6% |
| Recall | 84.6% |
| F1 | 81.5% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 3 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 4.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 12.
- Remaining missing launch-core facts: p08_g027, p08_g029, p08_g030, p08_g031, p08_g033, p08_g043, p08_g045, p08_g049.
- Standard-excluded source facts: p08_g021, p08_g022.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
