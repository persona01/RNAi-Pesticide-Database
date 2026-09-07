# AI Reader Benchmark V4 — deterministic paper-10 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 49 |
| Scored Gold facts | 49 |
| TP | 46 |
| FP unsupported | 16 |
| FN | 3 |
| Standard-excluded source facts | 0 |
| Precision | 74.2% |
| Recall | 93.9% |
| F1 | 82.9% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 5 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 10.
- Non-penalizing quality diagnostics: 1.
- Remaining unsupported facts: 16.
- Remaining missing launch-core facts: p10_g020, p10_g021, p10_g025.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
