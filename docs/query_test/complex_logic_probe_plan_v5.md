# Complex Logic Probe Plan v5

This batch expands the earlier complex-logic probes into the 15 direction
classes that were identified as the next useful coverage surface.

## Purpose

Each direction gets 10 probes. The goal is to stress the assistant on:

- multi-hop dependency handling
- boolean condition sets
- cross-table normalization
- evidence-strength scoring
- candidate recommendation
- counterfactual reasoning
- rare-species transfer
- missing-data handling
- conflicting evidence
- temporal trend analysis
- safety and off-target risk
- experimental constraint filtering
- multi-objective optimization
- cross-language mixed queries
- concept-plus-data validation

## Direction list

1. multi_hop_dependency
2. condition_set_ops
3. cross_table_normalization
4. evidence_strength_scoring
5. candidate_recommendation
6. counterfactual_reasoning
7. rare_species_transfer
8. missing_data_handling
9. conflicting_evidence
10. temporal_trend
11. safety_off_target
12. experimental_constraints
13. multi_objective_optimization
14. cross_language_mix
15. concept_data_validation

## Running the probe

Use the deterministic runner against the case file:

```bash
python backend/scripts/verify_probe_sets.py --cases docs/query_test/complex_logic_probe_cases_v5.json --output docs/query_test/probe_test_results_v5.json
```

## Recording rule

If a case fails, do not patch code in this step.
Write the real mismatch into the next planning note with:

- case id
- actual route
- actual shape
- whether clarification fired
- which constraint or signal was lost
- which layer is responsible: routing, scope, shape, slot binding, or clarification

## Status

This file should be updated only after the probe is run and the results are known.

## Latest run summary

- total cases: 150
- passed: 79
- failed: 71

Observed failure clusters:

1. `concept_data_validation` is being routed to `answer` instead of staying in a database-backed analytical path.
   - 10 cases failed
   - the assistant is treating concept-plus-data prompts as pure explanation requests
   - scope fields were often dropped along with the route change

2. `counterfactual_reasoning`, `rare_species_transfer`, `conflicting_evidence`, `temporal_trend`, `safety_off_target`, and `missing_data_handling` are mostly drifting into `explain`.
   - the main failure mode is route collapse, not clarification
   - some cases keep `database_query` but lose the intended shape
   - this suggests the “analysis + prediction” boundary is still too coarse

3. `multi_hop_dependency`, `cross_language_mix`, and `multi_objective_optimization` show partial shape drift.
   - multi-hop cases tend to collapse to `rank` or `explain`
   - cross-language cases often lose the mixed entity/method signal
   - multi-objective prompts are getting simplified into generic explanation or plain list behavior

4. Aggregate-style evidence probes still lose shape fidelity.
   - `cross_table_normalization`, `evidence_strength_scoring`, and `candidate_recommendation` have smaller but real failures
   - the failures are split between route, shape, and table coverage

5. Clarification did not fire in this batch.
   - the observed failures are not caused by over-clarification here
   - the main issue is route/shape collapse under mixed analytical and predictive language

Planning items to carry forward:

- separate concept-plus-data validation from pure explanation so the route does not collapse to `answer`
- keep prediction language from overriding the analytical shape
- preserve table scope when the question asks for database evidence plus model forecast
- treat multi-hop queries as one analytical task, not as a generic ranking fallback
- preserve mixed-language entity and method signals during routing and slot binding
- keep evidence-strength and multi-objective prompts on structured analytical paths instead of generic explanation
