# AI Reader Benchmark V4 — deterministic paper-06 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 31 |
| Scored Gold facts | 30 |
| TP | 30 |
| FP unsupported | 4 |
| FN | 0 |
| Standard-excluded source facts | 1 |
| Precision | 88.2% |
| Recall | 100.0% |
| F1 | 93.8% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 8.
- Non-penalizing quality diagnostics: 4.
- Remaining unsupported facts: 4.
- Remaining missing launch-core facts: none.
- Standard-excluded source facts: p06_g031.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
