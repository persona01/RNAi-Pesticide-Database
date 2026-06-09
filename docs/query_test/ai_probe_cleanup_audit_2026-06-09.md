# AI Assistant Cleanup Audit

Date: 2026-06-09

## Baseline

- Commit: `15ad3802`
- Message: `refactor(ai): replace legacy assistant pipeline with tool-plan architecture`
- Baseline full tests: 139 tests, 1 failure, 11 errors.
- Baseline v13 dry-run: 100/100.

## Removed

- Tool aliases: `sql_query`, `answer`, `open_table`, `clarify`,
  `query_database`, and `navigate`.
- Legacy plan conversion, component tuple compatibility, and
  `SingleTaskPlanPipeline`.
- `SlotValidator`, `CrossValidator`, planner prototypes, prototype tests, and
  database-extraction index tests.
- v3-v13 probe runners, cases, plans, results, speed snapshots, acceptance
  fixtures, backup files, trace/fix/restore scripts, and temporary containers.

## Replaced

- Old planner/probe suites are replaced by 128 v14 Tool-Plan cases.
- `backend/scripts/run_ai_assistant_stress_v14.py` provides component, SSE,
  fault-harness, and concurrent full-pipeline entries.
- Entity and gene index tests now use cache-file fixtures.

## Retained

- Public v2 response kinds: `answer`, `clarification`, `data_result`,
  `navigation`, and `error`.
- Structured tool-plan SQL execution through validated data tools.
- Semantic-frame v9/v10 evaluator and calibration assets.
- Production SSE diagnostics: `diag_ai_latency.py`,
  `diag_ai_latency_suite.py`, `ai_production_probe.py`, and `sse_client.py`.

## Verification

- Unit tests: 64 passed, 0 failures, 0 errors.
- v14 dry-run: 128 cases valid, continuous IDs, formal-tool whitelist only.
- v14 component entry: 16 passed, 0 failures.
- Live SSE smoke remains environment-dependent and requires a running backend.
