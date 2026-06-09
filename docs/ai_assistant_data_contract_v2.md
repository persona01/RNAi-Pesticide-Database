# AI Assistant segmented data contract v2

## Decision

The assistant uses one contract specification split across adjacent pipeline seams. Pydantic v2 models under `backend/services/contracts/` are the source of truth. Generated JSON Schemas under `src/contracts/generated/` are committed and validated by AJV v8.

`PipelineContext` is private orchestrator state. Module boundaries accept explicit contract models, not the context object.

## Contracts

1. `RetrievalEvidence`: query surface, table hints, candidates, source, score, table scope, and index version.
2. `TrustedSlots`: trusted tables, filters, entities, conflicts, and candidate provenance.
3. `PlanProposal`: strict request plan with tool-discriminated subplans.
4. `ValidatedPlan`: guarded subplan, trusted-slot coverage, filter fingerprints, and contract fingerprint.
5. `CompiledQuery`: read-only SQL, parameters, source plan, tables, applied filter fingerprints, and limit.
6. `ToolResult`: `success | failure`, with stable result and error shapes.
7. `AssistantResponse` and `SSE envelope`: five response kinds and five stream event kinds.

Every top-level contract requires `contract_version="2.0"` and `request_id`. Multi-task objects use `subplan_id`. Unknown fields are rejected.

## Runtime rules

- Planner JSON is validated before Guard.
- Data-tool contract failure permits one full-plan regeneration.
- Concept, navigation, clarification, and schema lookup do not regenerate.
- Guard never fills semantic fields.
- Executor only accepts `ValidatedPlan`.
- SQL builder only returns `CompiledQuery`.
- Trusted filters are linked to SQL through fingerprints.
- Contract failure stops the seam and emits one `failed` SSE terminal event.
- SSE sequence starts at zero, increases by one, and ends with exactly one `complete` or `failed`.
- `[DONE]`, `mode`, `sql_query`, and `sql_result` are not public v2 fields.

## Commands

```text
python backend/scripts/generate_ai_contract_schemas.py
python backend/scripts/generate_ai_contract_schemas.py --check
python -m unittest discover -s backend/tests -p "test_*.py"
pnpm test
pnpm lint
pnpm build
python backend/scripts/run_ai_assistant_stress_v14.py --dry-run
python backend/scripts/run_ai_assistant_stress_v14.py --entry component
python backend/scripts/run_ai_assistant_stress_v14.py --entry fault_harness --enable-faults
python backend/scripts/run_ai_assistant_index_chain_v14_1.py
```

## Release rule

Backend and frontend v2 changes ship atomically. There is no dual-format response adapter or parallel endpoint.
