# Rare Pest and Gene Probe Plan v2

This second probe set is intentionally different from the first rare-item batch.

## Purpose

The first batch mainly exposed two issues:
- tail species and tail genes were still being forced into over-specific deterministic paths
- some rare-item questions were phrased too similarly to the earlier regression set

This v2 set changes both the entities and the question forms.

## Baseline from the last test run

The current regression baseline is `docs/query_test/probe_test_results.json`:
- 33 cases total
- 14 passed
- 19 failed

Rare-item failures in that run were concentrated in:
- `RP02 / RP03 / RP04 / RP05 / RP06 / RP08`
- `RP09 / RP10 / RP11 / RP12`
- `RP13 / RP16`

That result is the reason for this second batch. It is meant to probe a different tail surface, not to repeat the first probe language.

## Selection rules

1. Use species that are not reused from the first rare-item batch when possible.
2. Use a different mix of question forms:
   - list
   - compare
   - rank
   - distribution
   - explain
3. Prefer real records already present in the database.
4. Keep the questions distinct from the initial batch wording.
5. Include both species-level and gene-level probes.
6. Include at least one multi-gene comparison and one cross-species comparison.

## What to measure

For each probe, record:
- route: `product_help`, `database_query`, `answer`, or `clarify`
- shape: `list`, `rank`, `distribution`, `compare`, `lookup`, `explain`, or `unknown`
- whether the rare species stays anchored to the exact scientific name
- whether the rare gene remains distinct from adjacent genes in the same species
- whether the assistant avoids collapsing tail entities into a common fallback

## Notes

This batch is still a deterministic probe set.
The policy decision that rare items may later be allowed to fall into `ambiguous -> LLM` is documented separately.
This file is only for coverage and regression probing.
