# AI Reader Benchmark V4 — deterministic paper-09 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 20 |
| TP | 18 |
| FP unsupported | 1 |
| FN | 2 |
| Standard-excluded source facts | 0 |
| Precision | 94.7% |
| Recall | 90.0% |
| F1 | 92.3% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 8.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 1.
- Remaining missing launch-core facts: p09_g014, p09_g018.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
