# Backend File Classification

Updated: 2026-06-13

## Keep

- Flask/runtime entrypoints: `backend/app.py`, `backend/config.py`, `backend/runtime_env.py`, Docker and supervisord config.
- Public API routes under `backend/api/`.
- Core data/search/database modules used by table, search, stats, sequence, and export routes.
- Active assistant files:
  - `backend/services/ai_service.py`
  - `backend/services/assistant_help.py`
  - `backend/services/assistant_runtime_guards.py`
  - `backend/services/deepseek_http_client.py`
  - `backend/services/request_limiter.py`
  - `backend/services/ai_indexes/`
  - `backend/services/contracts/`
  - `backend/services/v16/`
  - `backend/scripts/run_ai_assistant_evidence_v16.py`
  - `backend/scripts/run_ai_assistant_evidence_v16_smoke.py`
- AI article search files: `backend/services/ai_article_search_*`, worker scripts, and queue/database helpers.
- Maintenance and diagnostic scripts that do not import removed V14/V15 assistant modules.

## Removed

The V14/V15 assistant runtime and tests were deleted after the active endpoint was consolidated onto V16. Removed areas include:

- V15 `evidence_workflow_v15` and `contracts/evidence_v15`.
- Old tool-plan stack: router, semantic policy, plan generation/guard/executor, SQL builder, old tool registry/executor, response synthesizer, and related helpers.
- V14/V15 runners, case files, reports, and semantic-policy probe assets.
- Unit tests that targeted the removed runtime.

## Current Test Focus

Use V16 workflow tests and the V16 SSE runner for assistant validation. Historical V14/V15 reports are intentionally absent and should not be regenerated.
