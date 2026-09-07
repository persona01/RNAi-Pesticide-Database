# AI Reader Benchmark V4 — deterministic paper-09 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 20 |
| TP | 17 |
| FP unsupported | 0 |
| FN | 3 |
| Standard-excluded source facts | 0 |
| Precision | 100.0% |
| Recall | 85.0% |
| F1 | 91.9% |
| Ineligible contexts | 2 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 3.
- Non-penalizing quality diagnostics: 3.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p09_g009, p09_g011, p09_g018.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
