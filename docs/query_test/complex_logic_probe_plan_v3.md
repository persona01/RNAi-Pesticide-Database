# Complex Logic Probe Plan v3

This batch is designed to stress the assistant's logic boundaries without
introducing any new code-level fixes.

## Purpose

The v3 probe set focuses on the failure modes we still want to expose:

- compare collapsing into list or rank
- rank collapsing into list
- distribution collapsing into compare or list
- explain collapsing into list
- count and negative-filter queries losing a constraint
- accidental clarification on queries that already have enough structure

## Selection rules

1. Keep each question short and direct.
2. Use a different mix of species and genes than v2.
3. Keep one dominant logical intent per case.
4. Include some multi-constraint questions so the plan builder has to preserve all filters.
5. Avoid writing special-case code for any single prompt.

## Running the probe

Use the deterministic probe runner against this case file:

```bash
python backend/scripts/verify_probe_sets.py --cases docs/query_test/complex_logic_probe_cases_v3.json --output docs/query_test/probe_test_results_v3.json
```

## What to record

Do not patch the code when a mismatch appears.
Instead, write the mismatch into the next planning note with:

- case id
- actual route
- actual shape
- whether clarification fired
- which constraint was lost
- whether the issue belongs to routing, shape resolution, slot binding, or clarification

## Findings from the latest run

Latest run summary:

- total cases: 100
- passed: 24
- failed: 76

Observed failure clusters:

1. `compare` is still unstable.
   - 8 cases degraded to `list`
   - 4 cases degraded to `unknown`
   - 8 cases kept `compare` but still lost the full default research scope

2. `rank` keeps the shape, but the scope is too narrow.
   - all 20 `rank` cases preserved `rank`
   - 12 of them still failed because the table set was reduced instead of staying on the expected research scope

3. `distribution` is split between correct shape and `list`.
   - 8 cases stayed `distribution`
   - 8 cases collapsed to `list`
   - 4 cases also triggered unnecessary clarification

4. `explain` is mixed with `compare`.
   - 8 cases stayed `explain`
   - 4 cases collapsed to `compare`
   - 8 cases also triggered unnecessary clarification

5. `count` is recognized, but the scope is inconsistent.
   - all 10 `count` cases preserved `count`
   - all 10 still lost the expected research table coverage

6. `list` still drifts on negative-filter prompts.
   - 4 cases stayed `list`
   - 2 cases drifted to `distribution`
   - 4 cases triggered unnecessary clarification

7. Clarification is still too broad.
   - 26 cases triggered `ambiguous_target_pest`
   - the false-positive clarification cases are concentrated in `rank`, `explain`, `count`, and `list`

Planning items to carry forward:

- tighten clarification so it only fires on genuine user-resolvable species ambiguity
- stop compare/rank/distribution from reusing the same fallback logic
- preserve full default research scope for aggregate shapes instead of narrowing to a partial table set
- keep negative-filter list prompts in `list` instead of drifting into `distribution`
- treat `explain` as a first-class analytical shape instead of a fallback to compare or list
