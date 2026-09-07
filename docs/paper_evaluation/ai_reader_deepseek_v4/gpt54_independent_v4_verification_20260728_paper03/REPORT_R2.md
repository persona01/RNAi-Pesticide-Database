# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 14 |
| Scored Gold facts | 13 |
| TP | 12 |
| FP unsupported | 4 |
| FN | 1 |
| Standard-excluded source facts | 1 |
| Precision | 75.0% |
| Recall | 92.3% |
| F1 | 82.8% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 0.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 4.
- Remaining missing launch-core facts: p03_g013.
- Standard-excluded source facts: p03_g002.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
- paper-03 is a historical development paper; this retrospective random test is not an unseen holdout.
