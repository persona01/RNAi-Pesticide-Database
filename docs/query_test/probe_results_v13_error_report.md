# AI Assistant Accuracy Probe v13 Error Report

Generated from: `docs/query_test/probe_results_v13.json`

Result timestamp: `2026-06-05T19:26:08.428853+08:00`

Report timestamp: `2026-06-05`

## Executive Summary

Latest v13 run contains 100 business cases, 0 environment errors, 84 passes, and 16 failures. Business pass rate is 84.0%.

This run executed after Docker backend sync/restart. Goal for anti-overfit pass was to reduce probe-specific rules while staying above 75/100. Result exceeded target and improved from previous 81/100 to 84/100.

Main hardening done:

- Removed exact production checks for `sql result + followup` and `which pests/genes/records have`.
- Replaced those with broader response-contract and entity-value-list structure checks.
- Restored legal LLM filter additions during plan merge while preserving trusted filters.
- Added `metadata.rejected_llm_filters` for rejected conflicts.
- Added `followup_policy=skipped` for SQL responses.
- Restricted low-score gene binding to strong trigger contexts.

## Run Health

| Metric | Value |
| --- | ---: |
| Case count | 100 |
| Business cases | 100 |
| Environment errors | 0 |
| Pass | 84 |
| Fail | 16 |
| Pass rate | 84.0% |
| Trace cases with plan summary | 100 |
| Trace cases with timings | 100 |
| Trace cases with slot fixes | 100 |

## Layer Results

| Layer | Focus | Pass/Total | Pass rate | Read |
| --- | --- | ---: | ---: | --- |
| T0 | contract observability | 5/6 | 83.3% | One conceptual-vs-database route failure remains. |
| T1 | capability route | 12/12 | 100.0% | Stable. |
| T2 | index reference | 13/14 | 92.9% | One gene/index-to-slot case remains. |
| T3 | slot binding | 10/14 | 71.4% | Presence/schema slot issues remain. |
| T4 | semantic shape skeleton | 9/12 | 75.0% | Lookup/list and SQL edge cases remain. |
| T5 | prompt LLM plan | 11/13 | 84.6% | Improved after legal LLM filters were retained. |
| T6 | data passing | 7/11 | 63.6% | Plan propagation and paired filters remain. |
| T7 | SQL validation execution | 10/10 | 100.0% | Strong. |
| T8 | response grounding | 7/8 | 87.5% | Response-contract case still passes after de-overfit. |

## Failure Shape

| First observable failure | Count | Interpretation |
| --- | ---: | --- |
| `slot` | 6 | Remaining top risk: missing trusted filters, presence filters, and paired species/gene filters. |
| `plan` | 4 | Expected columns/tables still missing in a few deterministic skeleton cases. |
| `sql` | 2 | Missing SQL or empty-result recovery still wrong. |
| `index` | 2 | Index evidence not observable as bound slots. |
| `route` | 1 | Non-SQL contract routed as database query. |
| `shape` | 1 | One count/list boundary remains. |

## Failed Cases

| Case | Layer | First failure | Actual route | Actual shape | Key errors |
| --- | --- | --- | --- | --- | --- |
| V13-004 | T0 | route | database_query | list | Expected `concept_answer`; got SQL result. |
| V13-023 | T2 | slot | database_query | list | Missing `Target Gene = CHS1`. |
| V13-036 | T3 | plan | database_query | list | Expected tool/tables/columns missing. |
| V13-037 | T3 | plan | database_query | list | Plan fields missing; SQL missing. |
| V13-044 | T3 | slot | database_query | list | Missing `GenBank/Accession IS NOT NULL`. |
| V13-046 | T3 | sql | database_query | list | Empty result still becomes query correction. |
| V13-052 | T4 | index | database_query | list | Index/bound filters not observable; expected lookup. |
| V13-055 | T4 | slot | database_query | list | Missing `Phenotype IS NOT NULL`. |
| V13-056 | T4 | sql | database_query | distribution | Missing SQL; validation error. |
| V13-062 | T5 | slot | database_query | count | Missing `RNA Type = dsRNA`. |
| V13-069 | T5 | slot | database_query | list | Missing `Phenotype LIKE %mortality%`. |
| V13-073 | T6 | slot | database_query | list | Missing paired `Target Gene = CHS1` and `Target Pest = Bemisia tabaci`. |
| V13-074 | T6 | plan | database_query | compare | Expected tool/tables/columns missing. |
| V13-075 | T6 | plan | database_query | list | Expected tool/tables/columns missing. |
| V13-079 | T6 | shape | database_query | count | Expected list; got count. |
| V13-093 | T8 | index | database_query | list | Index/bound filters not observable. |

## Anti-Overfit Checks

| Check | Result |
| --- | --- |
| Exact production rule `sql result.*followup` | Removed from `backend/services`. |
| Exact production rule `which pests/genes/records have` | Removed from `backend/services`. |
| SQL response followup behavior | Kept via `followup_policy=skipped`. |
| Legal LLM extra filters | Retained when non-conflicting. |
| Conflicting LLM filters | Rejected and observable in metadata. |
| Low-score gene binding | Requires strong trigger. |

## Next Plan

Next round should not chase broad shape/router changes. Highest leverage now:

1. Slot/index observability:
   - Fix CHS1 gene binding and paired pest/gene propagation.
   - Ensure index-derived filters appear in `bound_slots`, `trusted_filters`, and `plan_summary`.

2. Presence filters:
   - Add schema-backed presence extraction for `GenBank/Accession` and `Phenotype`.
   - Preserve `{operator: "IS NOT", value: None}` end-to-end.

3. Empty-result behavior:
   - If trusted SQL executes successfully with zero rows, return grounded `sql_result`, not `query_correction`.

4. Narrow plan field fixes:
   - Target V13-036, V13-037, V13-074, V13-075 only.
   - Avoid changing SQL contract or broad route rules.

## Test Policy

- Sync Docker before every HTTP smoke/full run.
- Do not use full v13 as inner-loop feedback.
- Keep anti-overfit near-miss unit tests.
- Generated Markdown must stay UTF-8 without BOM.
