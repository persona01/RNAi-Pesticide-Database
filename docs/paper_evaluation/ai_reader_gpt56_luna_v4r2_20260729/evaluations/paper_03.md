# AI Reader Benchmark V4 — deterministic paper-03 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 20 |
| Scored Gold facts | 19 |
| TP | 16 |
| FP unsupported | 0 |
| FN | 3 |
| Standard-excluded source facts | 1 |
| Precision | 100.0% |
| Recall | 84.2% |
| F1 | 91.4% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 9.
- Non-penalizing quality diagnostics: 1.
- Remaining unsupported facts: none.
- Remaining missing launch-core facts: p03_g010, p03_g011, p03_g018.
- Standard-excluded source facts: p03_g020.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
