# Three-case real-LLM retest report

## Run definition

- Population: the 21 historical failure cases reviewed in `contract_v3_21_retest_real_user_review_20260729.json`
- Sampling method: `random.Random(20260729).sample(case_ids, 3)`
- Fixed seed: `20260729`
- Selected cases: `V16-DG-E-002`, `V16-DG-E-004`, `V16-DG-N-010`
- Execution: current V16 production HTTP/SSE chain, one worker, one real-LLM run per case
- Retry count: 0
- Result modification or post-run repair: none
- Scoring standard: `real_user_gold_standard.md`

## Results

| Case | Question | Terminal result | Real-user score | Usable | Root cause |
|---|---|---|---:|---:|---|
| V16-DG-E-002 | Return Plutella xylostella knockdown percentages without mixing mortality or LC50 values. | `error` | 0.00 | No | The Planner produced an entity-grounding intent with an empty `satisfies_requirement_ids`. Validation failed twice with `planner_missing_requirement_reference`, so no query or user-visible answer was produced. |
| V16-DG-E-004 | Return raw effect records with low confidence when numeric parsing fails. | `error` | 0.00 | No | Evidence `e4` reached the Judge and was accepted, but the Composer claimed that all retrieved records had confidence `0.9`. The claim was not supported by the cited evidence, triggering `V16_COMPOSER_UNSUPPORTED_CLAIMS`; no user-visible answer was produced. |
| V16-DG-N-010 | Count the vATPase family without binding the query only to vATPase A. | `error` | 0.00 | No | The Planner produced a gene-grounding intent with an empty `satisfies_requirement_ids`. Validation failed twice with `planner_missing_requirement_reference`, so the family count was never executed. |

## Aggregate metrics

- Mean real-user score: `0.000`
- Usable success rate (score >= 0.50): `0/3 = 0%`
- Strict success rate (score >= 0.75): `0/3 = 0%`
- Complete correctness rate (score = 1.00): `0/3 = 0%`
- Runner contract pass rate: `0/3 = 0%`
- Technical network or capacity failures: `0`
- Total wall time: approximately `245.5 s`
- Mean wall time per case: approximately `81.8 s`

## Interpretation

The zero score was not caused by an exhaustive-record gold requirement. Under the current real-user standard, `V16-DG-E-002` and `V16-DG-E-004` may return sufficiently correct representative records. `V16-DG-N-010` requires an exact family count computed from the complete matching set, but it does not require displaying every matching row.

The observed failures are chain-execution failures:

1. Requirement-reference binding blocked two otherwise plausible grounding intents before deterministic retrieval.
2. The remaining case reached accepted evidence, but an unsupported Composer summary caused the entire answer to be discarded instead of returning a supported partial result.

This report records the frozen one-pass outcome. No correction, retry, or code change was applied after observing the results.
