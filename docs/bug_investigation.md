# PDF Extraction Bug Investigation

This note summarizes the deprecated extraction failure path and the current replacement path.

The runtime extraction entry is now:

- `POST /api/downstream_reference/extract`
- `backend/api/downstream_reference_routes.py`
- `backend/scripts/downstream_reference_worker.py`

The deprecated extraction chain used a dedicated document upload route and a separate worker.
That old chain has been removed from the application runtime.

## Current debugging focus

When debugging extraction failures, check the downstream reference pipeline in this order:

1. Request validation in `backend/api/downstream_reference_routes.py`
2. Queue persistence in `backend/backend_operator/downstream_reference_db.py`
3. Task execution in `backend/scripts/downstream_reference_worker.py`
4. LLM and parsing logic in `backend/services/downstream_reference_extractor.py`
5. Error reporting in `backend/backend_operator/error_report.py`

## Common failure classes

- missing or invalid session headers
- file upload and path handling issues
- database lock contention
- malformed extraction output from the LLM layer
- cancellation and retry handling problems

## Recommended checks

- confirm the request reaches `/api/downstream_reference/extract`
- confirm the worker claims the task
- confirm task state advances from `queued` to `processing` to `done`
- confirm the response payload includes `task_id` and `data`
