# Complex Logic Probe Plan v4

This batch combines database-backed analysis with external model prediction.
The goal is to expose whether the assistant can keep both signals in one
structured answer without collapsing the query into a weaker shape.

## Purpose

The v4 probe set focuses on hybrid reasoning:

- observed database evidence plus predicted ranking
- observed distributions plus forecasted distributions
- explanatory analysis plus model-driven expectation
- candidate list generation plus prediction-based prioritization

## Selection rules

1. Use the same core analytical shapes as earlier batches.
2. Add explicit prediction language to every question.
3. Keep the database evidence and the model forecast in the same prompt.
4. Avoid turning prediction language into a pure concept question.
5. Keep one dominant shape per case even when the question asks for both analysis and prediction.

## Expected failure modes

This probe set is designed to surface:

- compare collapsing into list or unknown when prediction language appears
- rank collapsing into list when external forecast terms are added
- distribution collapsing into compare or list
- explain collapsing into compare or list
- candidate-list prompts losing the prediction cue

## Running the probe

Use the deterministic probe runner against this case file:

```bash
python backend/scripts/verify_probe_sets.py --cases docs/query_test/complex_logic_probe_cases_v4.json --output docs/query_test/probe_test_results_v4.json
```

## What to record

When a mismatch appears, do not patch the code in this step.
Write the issue into the next planning note with:

- case id
- actual route
- actual shape
- whether clarification fired
- whether the prediction cue was lost
- whether the issue belongs to routing, shape resolution, slot binding, scope selection, or clarification

## Status

This section should be updated only after the probe run, based on actual results.
