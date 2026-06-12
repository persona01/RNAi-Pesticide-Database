# AI Assistant Thinking Speed Test Plan v15

## Purpose

This suite measures the practical thinking speed of the RNAi Database AI assistant
across question classes that map to the current backend pipeline:

- capability routing
- retrieval
- LLM plan generation
- SQL/tool execution
- response synthesis
- SSE first-event responsiveness

The suite is intended to complement `ai_assistant_new_arch_stress_cases_v14.json`.
v14 focuses on architecture and contract stress. v15 focuses on latency shape,
slow-path detection, and complexity-sensitive performance.

## Metrics

Primary metrics:

- `first_event_ms`: elapsed time until the first SSE event.
- `total_ms`: elapsed time until terminal SSE completion or failure.
- `timings.route`: intent/capability routing time.
- `timings.retrieval`: schema/entity/value retrieval and semantic preparation time.
- `timings.llm`: LLM planning or conceptual answer time.
- `timings.db`: validated tool and SQL execution time.
- `timings.synthesis`: final answer synthesis time.

Secondary metrics:

- `event_count`
- `final_response_seen`
- `regeneration_attempted`
- `plan_type`
- `error_rate`
- `hang_rate`

## Case Groups

| Group | Scope | Expected speed profile |
| --- | --- | --- |
| SPEED-A | Fast route, navigation, help, concept answers | Fast first event, no database execution for non-data questions |
| SPEED-B | Simple database record lookup | Single validated data query with bounded SQL execution |
| SPEED-C | Aggregation and ranking | More planning work than simple lookup, still single-plan in most cases |
| SPEED-D | Comparison analysis | More complex planning; multi-plan is acceptable |
| SPEED-E | Ambiguous requests and clarification | Fast clarification, no unnecessary database execution |
| SPEED-F | Multi-turn continuation | Context should not add large routing overhead |
| SPEED-G | Concurrent full-pipeline runs | Detect latency degradation under mixed workload |

## Pass Guidelines

Initial budgets are intentionally conservative because live LLM latency varies.
Tighten these after collecting local baseline runs.

| Case class | P95 `total_ms` | P95 `first_event_ms` |
| --- | ---: | ---: |
| Navigation/help | 4000 | 500 |
| Concept answer | 6000 | 700 |
| Simple database query | 8000 | 700 |
| Aggregation | 10000 | 900 |
| Comparison | 12000 | 1000 |
| Clarification | 5000 | 700 |
| Multi-turn | 10000 | 900 |

Failure signals:

- terminal SSE event is missing
- timeout occurs
- expected formal tool is not observed
- concept/navigation questions trigger database tools
- database questions return only conceptual answers
- `regeneration_attempted` rate is unexpectedly high
- P95 latency is more than 3 times P50 for the same case class

## Suggested Local Run

When a v15 runner is added, run against the local SSE service:

```powershell
python backend\scripts\run_ai_assistant_thinking_speed_v15.py --base-url http://localhost:5000 --workers 8 --repetitions 3
```

Until then, these cases can be adapted into the existing v14 SSE runner because
they preserve the same high-level fields: `id`, `entry`, `question`, `turns`,
`expected`, and `performance`.
