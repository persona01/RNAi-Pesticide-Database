# AI Reader Benchmark V4 — deterministic paper-09 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 20 |
| TP | 17 |
| FP unsupported | 4 |
| FN | 3 |
| Standard-excluded source facts | 0 |
| Precision | 81.0% |
| Recall | 85.0% |
| F1 | 82.9% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 1 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 4.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: 4.
- Remaining missing launch-core facts: p09_g005, p09_g012, p09_g014.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
