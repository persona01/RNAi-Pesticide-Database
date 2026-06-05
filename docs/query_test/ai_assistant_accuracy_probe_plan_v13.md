# AI Assistant Accuracy Probe v13

## Purpose

v13 is an architecture-layered accuracy probe for the AI assistant. It is not a
latency benchmark and does not replace the v12 answer-mode branch probe. Its
main job is to identify whether a case is correct and where the earliest
observable failure appears in the full chain.

The probe runs with 4 workers by default to reduce wall-clock time. Each case
uses an isolated `session_id` so concurrent execution does not contaminate
conversation state.

## Probe Files

- Cases: `docs/query_test/ai_assistant_accuracy_probe_cases_v13.json`
- Runner: `backend/scripts/run_probe_v13.py`
- Results: `docs/query_test/probe_results_v13.json`

Run examples:

```powershell
python backend\scripts\run_probe_v13.py --dry-run
python backend\scripts\run_probe_v13.py --base-url http://127.0.0.1:5000
python backend\scripts\run_probe_v13.py --workers 2 --actor-prefix probe-v13-local
```

## Coverage Matrix

The requested layer distribution originally summed to 102 cases. v13 keeps the
hard contract at 100 cases and folds two prompt/data-passing variants into
neighboring cases.

| Layer | Count | Focus |
| --- | ---: | --- |
| T0 contract observability | 6 | Response contract, metadata, timing, plan summary, diagnosable errors |
| T1 capability route | 12 | Product help, concept answer, navigation, database query, ambiguous boundary |
| T2 index reference | 14 | Species aliases, gene aliases, schema aliases, value enums, false positives |
| T3 slot binding | 14 | Field-value slots, presence filters, LIKE, enum canonicalization, compare cohorts |
| T4 semantic shape skeleton | 12 | list/count/distribution/rank/compare/lookup/clarify shapes |
| T5 prompt LLM plan | 13 | Tool call, JSON fallback, prompt injection, mixed language, answer-vs-SQL conflict |
| T6 data passing | 11 | `hints -> ctx -> bound -> semantic_ir -> llm_plan -> validated_plan -> metadata` |
| T7 SQL validation execution | 10 | Heterogeneous UNION, missing-column padding, invalid column/order/group fixes |
| T8 response grounding | 8 | Markdown grounding, display limits, empty followups, clarify contract |

## Case Contract

Each case carries:

- `id`, `group`, `layer`, `question`
- `expected_route`, `expected_tool`, `expected_answer_mode`, `expected_shape`
- `expected_tables`, `expected_filters`, `expected_select`, `expected_group_by`, `expected_aggregations`
- `expected_trace` for observable stage-specific requirements
- `negative_assertions` for forbidden fallback/error modes
- `fault_targets` for failure aggregation

The runner validates that all 100 cases have the required fields and sequential
ids `V13-001` through `V13-100`.

## Scoring

The runner scores these fields independently:

- `route_pass`
- `index_pass`
- `slot_pass`
- `shape_pass`
- `plan_pass`
- `sql_pass`
- `response_pass`
- `overall_pass`

`overall_pass` requires every observable scoring field to pass and no
environment error. Missing trace observability is reported as a layer failure
when the case explicitly expects that trace.

HTTP 429, request timeout, and request exceptions are marked as
`environment_error`. They are excluded from business accuracy but included in
the run health summary.

## Reporting

The result JSON reports:

- overall business pass rate
- environment error count
- pass/fail grouped by T layer
- failure counts grouped by `fault_targets`
- per-case first observable failure layer
- actual route, tool, shape, answer mode, SQL, metadata summary, and latency

Latency is recorded for diagnosis only. It is not a pass/fail criterion for v13.
