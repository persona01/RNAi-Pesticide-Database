# AI Reader Benchmark V4 — deterministic paper-05 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 21 |
| Scored Gold facts | 21 |
| TP | 17 |
| FP unsupported | 1 |
| FN | 4 |
| Standard-excluded source facts | 0 |
| Precision | 94.4% |
| Recall | 81.0% |
| F1 | 87.2% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 5.
- Non-penalizing quality diagnostics: 0.
- Remaining unsupported facts: 1.
- Remaining missing launch-core facts: p05_g011, p05_g012, p05_g018, p05_g019.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
