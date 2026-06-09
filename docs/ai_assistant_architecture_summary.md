# AI Assistant Architecture Summary

Updated: 2026-06-09

## Current Runtime Contract

Production request planning uses one unified path:

```text
query
-> RetrievalHints
-> CapabilityRouter
-> TrustedSlotBinder
-> SemanticIR
-> PlanningEvidence
-> PlanGenerationPipeline
-> PlanPosthocGuard
-> PlanValidator/SqlBuilder
-> PlanGraphExecutor/ToolExecutor
```

`PlanGenerationPipeline` owns both single-task planning and multi-task decomposition. The LLM must return `plan_type: single|multi` plus explicit subplans. Backend validation detects missing fields, trusted-slot coverage gaps, conflicts, and SQL compile failures. Backend code must not silently complete a planner proposal from deterministic templates.

## Evidence Boundary

Planning evidence contains:

- `route_prior`
- `trusted_slots`
- `semantic_ir`
- `retrieval_hints`
- `tool_registry`

Evidence is context for the planner and guard. It is not an executable plan and must not be merged into the proposal as hidden repair.

## Guard And Execution

`PlanPosthocGuard` checks each data subplan for:

- required tool/task/table fields
- trusted filter coverage
- route/semantic conflicts
- SQL compilation

First-pass gaps can request one regeneration. Second-pass gaps return planner validation errors. Valid `multi` plans execute through `PlanGraphExecutor`; valid `single` plans execute through `ToolExecutor`.

## Removed Legacy Runtime

The production runtime no longer uses deterministic plan builders, pre-planner multi-task gates, or post-planner field repair. Legacy probe outputs may still exist as historical artifacts, but they are not runtime contracts.
