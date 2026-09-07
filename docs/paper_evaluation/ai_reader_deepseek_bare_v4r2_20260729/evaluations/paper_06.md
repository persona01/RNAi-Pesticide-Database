# AI Reader Benchmark V4 — deterministic paper-06 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 31 |
| Scored Gold facts | 31 |
| TP | 23 |
| FP unsupported | 0 |
| FN | 8 |
| Standard-excluded source facts | 0 |
| Precision | 100.0% |
| Recall | 74.2% |
| F1 | 85.2% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 5.
- Non-penalizing quality diagnostics: 8.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p06_g003, p06_g011, p06_g013, p06_g014, p06_g015, p06_g016, p06_g018, p06_g031.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- The scoring scope was revised after prediction; this is a post-hoc standard correction, not a newly frozen holdout result.
