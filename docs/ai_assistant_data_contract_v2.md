# AI Assistant Data Contract

## Decision

The active assistant runtime is the AI Assistant evidence pipeline in `backend/services/ai_assistant/`. Public SSE response models remain in `backend/services/contracts/response.py`; V16 internal contracts live under `backend/services/ai_assistant/`.

## Runtime Rules

- The public endpoint is `/api/ai/chat/stream`.
- `backend/services/ai_service.py` is the only backend assistant orchestrator used by the route.
- Database-answer requests run through `AssistantWorkflow`.
- Planner states each user-visible task once; Compiler is the sole execution preflight validator.
- Deterministic requirement evaluation decides structural coverage; the LLM Judge checks semantic task, field, scope, and contradiction alignment.
- The LLM Judge is enabled by default.
- Judge decisions do not mutate execution evidence; one `EvidenceUse` records final use.
- Accepted partial evidence remains usable with explicit limitations.
- SSE output ends with exactly one terminal `result` or `error` payload.
- Legacy V14/V15 plan contracts and runners are not part of the active contract.

## Internal Contracts

- `ToolSpec.argument_slots` and `ToolSpec.field_slots` define executable tool parameters; `AnswerRequirement` is the sole user-semantic field, scope, source, and operation contract.
- Catalog prompt data is compact and opaque; Compiler validates against the live Catalog.
- Planner references use `value_from={tool_intent_id|evidence_id, output}`. Executor-only `value_from_evidence`, `value_origin`, and physical paths are not part of the Planner schema.
- Task needs contain only user-visible `answer_requirements`.
- Grounding is an execution dependency, never an answer sufficiency requirement.
- Execution facts are immutable; final evidence use has one role and one disposition.
- Composer only summarizes the accepted immutable evidence packet. Validation is read-only and does not remove or rewrite Composer output; there is no second LLM repair pass.
- Pagination carries `returned_count`, `total_count`, `offset`, `projection_truncated`, and `page_truncated`; an out-of-range page is not a database-empty result.

## Commands

```text
python scripts/contracts/generate_ai_contract_schemas.py
python scripts/contracts/generate_ai_contract_schemas.py --check
python -m unittest discover -s tests/backend -p "test_*.py"
python tools/evaluation/assistant/run_ai_assistant_evidence.py --help
pnpm test
pnpm lint
pnpm build
```

## Release Rule

Backend and frontend assistant contract changes ship atomically. There is no V14/V15 compatibility adapter.
