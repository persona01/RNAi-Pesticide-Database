# Complex Logic Probe Plan

This probe set checks whether the AI assistant can handle multi-constraint questions without collapsing them into a narrow canned answer.

The focus is on logic shape, not just retrieval:

- multiple constraints in one question
- combined filters across species, genes, methods, and values
- compare versus rank versus list boundary handling
- questions that require the assistant to keep a changed scope explicit

## What to measure

For each probe, record:

- route: `product_help`, `database_query`, `answer`, or `clarify`
- shape: `list`, `rank`, `distribution`, `compare`, `lookup`, `explain`, or `unknown`
- whether the assistant keeps all constraints in scope
- whether it silently drops a filter or comparison target
- whether the answer stays aligned with the intended analytical shape

## Design rules

1. Keep each question semantically dense but still answerable.
2. Do not mix pure support questions into this set.
3. Include both positive and negative constraints.
4. Use explicit comparison and aggregation language where needed.
5. Prefer one dominant intent per probe even when the logic is multi-step.
