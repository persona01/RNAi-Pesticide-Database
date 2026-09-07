# AI Reader Benchmark V4 — deterministic paper-10 evaluation

The newly generated frozen public result was evaluated under the V4 launch-semantic standard with independent gpt-5.4 verification.

| Metric | Value |
|---|---:|
| Source Gold facts | 49 |
| Scored Gold facts | 49 |
| TP | 14 |
| FP unsupported | 2 |
| FN | 35 |
| Standard-excluded source facts | 0 |
| Precision | 87.5% |
| Recall | 28.6% |
| F1 | 43.1% |
| Ineligible contexts | 0 |
| Strict owner misbindings | 0 |

## Deterministic audit

- Cross-field or relaxed semantic matches: 2.
- Non-penalizing quality diagnostics: 9.
- Remaining unsupported facts: 2.
- Remaining missing launch-core facts: p10_g003, p10_g004, p10_g005, p10_g006, p10_g007, p10_g009, p10_g010, p10_g013, p10_g014, p10_g015, p10_g016, p10_g017, p10_g018, p10_g019, p10_g020, p10_g025, p10_g029, p10_g031, p10_g032, p10_g033, p10_g034, p10_g035, p10_g036, p10_g037, p10_g038, p10_g039, p10_g041, p10_g042, p10_g043, p10_g044, p10_g045, p10_g046, p10_g047, p10_g048, p10_g049.
- Standard-excluded source facts: none.

## Limits

- One frozen paper only.
- Independent judge: gpt-5.4.
- No claim of multi-paper generalization or run-to-run stability.
