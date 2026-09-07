# AI Reader Benchmark V4 — deterministic paper-04 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 33 |
| Scored Gold facts | 33 |
| TP | 23 |
| FP unsupported | 0 |
| FN | 10 |
| Standard-excluded source facts | 0 |
| Precision | 100.0% |
| Recall | 69.7% |
| F1 | 82.1% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 8.
- Non-penalizing quality diagnostics: 10.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p04_g005, p04_g006, p04_g008, p04_g010, p04_g011, p04_g017, p04_g018, p04_g019, p04_g021, p04_g030.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
