# PDF Extraction Bug Investigation

This note summarizes the deprecated extraction failure path and the current replacement path.

The runtime extraction entry is now:

- `POST /api/AI_article_search/extract`
- `backend/api/ai_article_search_routes.py`
- `backend/scripts/ai_article_search_worker.py`

The deprecated extraction chain used a dedicated document upload route and a separate worker.
That old chain has been removed from the application runtime.

## Current debugging focus

When debugging extraction failures, check the AI_article_search pipeline in this order:

1. Request validation in `backend/api/ai_article_search_routes.py`
2. Queue persistence in `backend/backend_operator/ai_article_search_db.py`
3. Task execution in `backend/scripts/ai_article_search_worker.py`
4. LLM and parsing logic in `backend/services/ai_article_search_processor.py`
5. Error reporting in `backend/backend_operator/error_report.py`

## Common failure classes

- missing or invalid session headers
- file upload and path handling issues
- database lock contention
- malformed extraction output from the LLM layer
- cancellation and retry handling problems

## Recommended checks

- confirm the request reaches `/api/AI_article_search/extract`
- confirm the worker claims the task
- confirm task state advances from `queued` to `processing` to `done`
- confirm the response payload includes `task_id` and `data`

