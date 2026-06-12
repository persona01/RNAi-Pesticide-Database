# AI Assistant Data Contract

## Decision

The active assistant runtime is V16. Public SSE response models remain in `backend/services/contracts/response.py`; V16 internal contracts live under `backend/services/v16/`.

## Runtime Rules

- The public endpoint is `/api/ai/chat/stream`.
- `backend/services/ai_service.py` is the only backend assistant orchestrator used by the route.
- Database-answer requests run through `EvidenceWorkflowV16`.
- Planner output is validated as canonical V16 intent shape before compilation.
- Compiler receives only validated canonical intents.
- Judge decides task coverage and owns partial retry feedback.
- SSE output ends with exactly one terminal `result` or `error` payload.
- Legacy V14/V15 plan contracts and runners are not part of the active contract.

## Commands

```text
python backend/scripts/generate_ai_contract_schemas.py
python backend/scripts/generate_ai_contract_schemas.py --check
python -m unittest backend.tests.test_evidence_workflow_v16_smoke backend.tests.test_run_ai_assistant_evidence_v16_runner backend.tests.test_deepseek_http_client
python backend/scripts/run_ai_assistant_evidence_v16.py --help
python backend/scripts/run_ai_assistant_evidence_v16_smoke.py --help
pnpm test
pnpm lint
pnpm build
```

## Release Rule

Backend and frontend assistant contract changes ship atomically. There is no V14/V15 compatibility adapter.
