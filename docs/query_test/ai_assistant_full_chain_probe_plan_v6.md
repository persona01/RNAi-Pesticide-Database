# AI Assistant Full-Chain Probe Plan v6

This probe set is a broad pressure test for the whole AI assistant chain, not
only complex logical reasoning.

## Purpose

The v6 cases cover the main boundaries where the assistant has failed before:

- capability routing
- concept answer vs database lookup
- product help vs SQL planning
- frontend navigation vs record lookup
- entity extraction and value binding
- evidence lookup
- aggregate shape selection
- clarification boundaries
- multi-task decomposition
- fallback and error handling

## Case groups

- `concept_answer`: conceptual method questions should not query tables
- `product_help`: search/download/export help should not enter SQL planning
- `frontend_navigation`: explicit page navigation should not become record lookup
- `record_lookup`: simple table/species/value lookups should produce SQL list plans
- `evidence_lookup`: paper/study/report questions should list evidence records
- `aggregate_query`: count/rank/distribution questions should keep aggregate shape
- `entity_value_binding`: values such as `High efficiency` must not become species
- `clarification_boundary`: true ambiguity should clarify, noise should not
- `multi_task_chain`: compound questions should preserve subtask intent
- `failure_degradation`: incomplete or unsupported requests should degrade cleanly

## Running the probe

This set uses the same case-file layout as the other probe sets:

```bash
python backend/scripts/verify_probe_sets.py --cases docs/query_test/ai_assistant_full_chain_probe_cases_v6.json --output docs/query_test/probe_test_results_v6.json
```

Some v6 cases target product-help, navigation, and clarification behavior. If
the deterministic probe runner cannot fully represent one of those groups, use
the recorded mismatches as planning evidence rather than patching code directly.

## Recording rule

When a mismatch appears, do not patch code in this step. Record:

- case id
- actual route
- actual shape
- whether clarification fired
- whether the wrong layer took ownership
- whether slots, scope, or shape were lost

## Status

Not run yet.

## Latest run summary

- total cases: 100
- passed: 40
- failed: 60

Observed failure clusters:

1. `record_lookup`, `evidence_lookup`, and `aggregate_query` are routing correctly at the top level, but the shape layer still collapses them.
   - many record and evidence cases turned into `list`
   - aggregate cases kept the route but lost `count`, `rank`, or `distribution`
   - this suggests shape selection is still too shallow once the route is chosen

2. `product_help` and `frontend_navigation` are still leaking into database or answer paths.
   - help questions sometimes become `database_query`
   - navigation prompts sometimes become `product_help` or `database_query`
   - the assistant still does not keep help/navigation separate from content lookup

3. `concept_answer` is mostly correct, but a small number of prompts still drift into database lookup.
   - concept queries need stronger protection against table-name contamination

4. `entity_value_binding` is mostly routed correctly, but a few prompts still mis-handle value phrases and navigation-like phrasing.
   - this is a slot-binding boundary, not a clarification problem

5. `clarification_boundary` is still too permissive in the wrong places.
   - true ambiguity does not always trigger
   - some clearly resolvable prompts still take the wrong non-clarify path

6. `multi_task_chain` and `failure_degradation` show that compound or unsupported prompts still need clearer fallback behavior.
   - compound prompts should preserve the dominant analytical intent
   - unsupported prompts should degrade without inventing an unrelated route or shape

Planning items to carry forward:

- harden shape selection for record, evidence, and aggregate routes so they keep `list`, `count`, `rank`, or `distribution` as intended
- isolate help and navigation from the database query path
- keep concept questions from inheriting table-name hints
- tighten the boundary between value phrases and entity phrases
- make clarification fire only when the ambiguity is user-resolvable and actually blocks routing
- define a clearer fallback policy for multi-task and unsupported prompts
