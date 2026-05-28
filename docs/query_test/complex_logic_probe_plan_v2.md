# Complex Logic Probe Plan v2

This second complex-logic batch is intentionally different from the first one.

## Purpose

The first batch mainly exposed that the assistant was still collapsing:
- `compare` into `list`
- `rank` into `list`
- `distribution` into `compare` or `unknown`
- meta questions into canned retrieval shapes

This v2 set keeps the same structural goals, but changes the species, genes, and wording so it does not merely restate the first batch.

## Baseline from the last test run

The current regression baseline is `docs/query_test/probe_test_results.json`:
- 33 cases total
- 14 passed
- 19 failed

Complex-logic failures in that run were concentrated in:
- `CL01` compare -> list
- `CL03` rank -> list
- `CL05` compare -> list plus an unnecessary clarification
- `CL09` list -> rank
- `CL12` rank -> compare
- `CL14` distribution -> compare
- `CL16` explain -> list

That result is the reason this v2 batch exists.

## Selection rules

1. Use a different mix of species and genes from the first batch.
2. Keep the logical shape explicit, but avoid copying the first batch wording.
3. Use real entities already present in the dataset.
4. Include multi-constraint queries, but change the constraint composition.
5. Cover compare, rank, distribution, list, and explain again, but with different prompts.
6. Keep one dominant analytical intent per probe.

## What to measure

For each probe, record:
- route: `product_help`, `database_query`, `answer`, or `clarify`
- shape: `list`, `rank`, `distribution`, `compare`, `lookup`, `explain`, or `unknown`
- whether all constraints survive into the plan
- whether the assistant confuses one shape for another
- whether it introduces unnecessary clarification

## Notes

This set is for deterministic regression only.
The later policy choice to send rare items to `ambiguous -> LLM` is separate and does not change the structural requirements for complex logic.
