# AI Reader Benchmark V4 — deterministic paper-04 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 33 |
| Scored Gold facts | 33 |
| TP | 26 |
| FP unsupported | 2 |
| FN | 7 |
| Standard-excluded source facts | 0 |
| Precision | 92.9% |
| Recall | 78.8% |
| F1 | 85.2% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 2.
- Non-penalizing quality diagnostics: 5.
- Remaining unsupported facts: 2.
- Remaining missing launch-core facts: p04_g010, p04_g011, p04_g012, p04_g017, p04_g018, p04_g019, p04_g021.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
