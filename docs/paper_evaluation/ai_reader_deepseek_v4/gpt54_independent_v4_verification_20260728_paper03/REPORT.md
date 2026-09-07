# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 14 |
| Scored Gold facts | 14 |
| TP | 12 |
| FP unsupported | 9 |
| FN | 2 |
| Standard-excluded source facts | 0 |
| Precision | 57.1% |
| Recall | 85.7% |
| F1 | 68.6% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 0.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 9.
- Remaining missing launch-core facts: p03_g002, p03_g013.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
- paper-03 is a historical development paper; this retrospective random test is not an unseen holdout.
