# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 14 |
| Scored Gold facts | 14 |
| TP | 13 |
| FP unsupported | 3 |
| FN | 1 |
| Standard-excluded source facts | 0 |
| Precision | 81.2% |
| Recall | 92.9% |
| F1 | 86.7% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 1.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 3.
- Remaining missing launch-core facts: p03_g013.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
- paper-03 is a historical development paper; this retrospective random test is not an unseen holdout.
