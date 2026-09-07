# AI Reader Benchmark V4 — deterministic paper-10 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 49 |
| Scored Gold facts | 49 |
| TP | 32 |
| FP unsupported | 2 |
| FN | 17 |
| Standard-excluded source facts | 0 |
| Precision | 94.1% |
| Recall | 65.3% |
| F1 | 77.1% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 2 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 3.
- Non-penalizing quality diagnostics: 2.
- Remaining unsupported facts: 2.
- Remaining missing launch-core facts: p10_g013, p10_g014, p10_g015, p10_g016, p10_g017, p10_g018, p10_g019, p10_g020, p10_g021, p10_g022, p10_g024, p10_g025, p10_g029, p10_g043, p10_g044, p10_g045, p10_g046.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
