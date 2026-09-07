# AI Reader Benchmark V4 — deterministic paper-08 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard. No independent GPT judge was used.

| Metric | Value |
|---|---:|
| Source Gold facts | 54 |
| Scored Gold facts | 50 |
| TP | 48 |
| FP unsupported | 19 |
| FN | 2 |
| Standard-excluded source facts | 4 |
| Precision | 71.6% |
| Recall | 96.0% |
| F1 | 82.1% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 14 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 17.
- Non-penalizing quality diagnostics: 0.
- Remaining unsupported facts: 19.
- Remaining missing launch-core facts: p08_g027, p08_g028.
- Standard-excluded source facts: p08_g021, p08_g022, p08_g045, p08_g046.

## Limits

- One frozen paper only.
- No independent GPT judgment.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
- Paper 8 is a historical development paper; this retrospective random test is not an unseen holdout.
