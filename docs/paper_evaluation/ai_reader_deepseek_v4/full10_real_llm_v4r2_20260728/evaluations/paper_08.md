# AI Reader Benchmark V4 — deterministic paper-08 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 54 |
| Scored Gold facts | 50 |
| TP | 46 |
| FP unsupported | 14 |
| FN | 4 |
| Standard-excluded source facts | 4 |
| Precision | 76.7% |
| Recall | 92.0% |
| F1 | 83.6% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 4 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 17.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 14.
- Remaining missing launch-core facts: p08_g027, p08_g032, p08_g033, p08_g042.
- Standard-excluded source facts: p08_g021, p08_g022, p08_g045, p08_g046.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
