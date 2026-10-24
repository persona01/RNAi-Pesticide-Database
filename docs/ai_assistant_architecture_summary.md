# AI Assistant Architecture Summary

Updated: 2026-06-13

## Current Runtime

Production assistant requests are routed through the AI Assistant evidence workflow (`backend/services/ai_assistant/`):

```text
query
-> AssistantWorkflow
-> Planner
-> CanonicalIntentValidator
-> Compiler
-> DB tools
-> Judge
-> Composer/SSE response
```

`backend/services/ai_service.py` is the public SSE orchestrator. It delegates database-answer requests to `backend/services/ai_assistant/` and keeps product-help answer handling in `backend/services/assistant_help.py`.

## Runtime Boundaries

- Planner selects tools and emits canonical `argument_intent`.
- Canonical validation rejects non-canonical shape before compilation.
- Compiler only adapts validated canonical intents into executable parameters.
- Tool execution returns evidence, including advisory warnings when needed.
- Judge owns coverage decisions and partial retry feedback.
- Composer and SSE responses must not treat binding-only evidence as answer evidence.

## Removed Legacy Runtime

V14/V15 and the older tool-plan stack were removed from the active codebase. The runtime no longer uses `CapabilityRouter`, `PlanGenerationPipeline`, `PlanPosthocGuard`, `ToolExecutor`, `ResponseSynthesizer`, or V15 `EvidenceWorkflow`.
