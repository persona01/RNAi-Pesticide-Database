# AI Assistant Test Assets

## Current architecture

- Cases: `ai_assistant_new_arch_stress_cases_v14.json`
- Design: `ai_assistant_new_arch_stress_plan_v14.md`
- Generator: `backend/scripts/generate_ai_assistant_new_arch_stress_v14.py`
- Runner: `backend/scripts/run_ai_assistant_stress_v14.py`

Validate all 128 cases without a running service:

```powershell
python backend\scripts\run_ai_assistant_stress_v14.py --dry-run
```

Run one live entry against the SSE endpoint:

```powershell
python backend\scripts\run_ai_assistant_stress_v14.py --entry http_sse --base-url http://localhost:5000
```

The runner supports `component`, `http_sse`, `fault_harness`, and `full_pipeline`
entries. Use `--workers` and `--repetitions` for concurrent performance runs.
Use `--profile smoke|standard|stress` to select tiered runs. The current
stress tier is capped at 8 workers and is meant as a controlled capacity
baseline, not a hard saturation run. When `--output` is set, the runner now
appends a `*.jsonl` checkpoint alongside the final JSON report so interrupted
runs keep partial results on disk and resume from them on the next invocation.

## Semantic-frame assets

The semantic-frame v9/v10 cases, plans, results, review, and calibration files are
retained because these independent tools still consume them:

- `backend/scripts/evaluate_semantic_frame_policy.py`
- `backend/scripts/generate_semantic_frame_policy_v10.py`
- `backend/scripts/calibrate_semantic_policy_weights.py`

These assets test semantic-frame policy behavior, not the retired assistant
pipeline.
# Current assistant suites

- `ai_assistant_new_arch_stress_cases_v14.json`: 128 Tool-Plan architecture cases.
- `ai_assistant_index_chain_cases_v14_1.json`: 24 cache/index-chain cases covering missing, corrupt and stale caches, alias conflicts, gene pollution, table scope, schema evolution, and concurrent reads.
- `ai_assistant_thinking_speed_cases_v15.json`: 35 thinking-speed cases covering fast routing, simple database lookup, aggregation, comparison, ambiguity handling, multi-turn continuation, and concurrent full-pipeline latency.
- `ai_assistant_thinking_speed_plan_v15.md`: v15 speed-test metric definitions, case groups, and pass guidelines.
- `backend/scripts/run_ai_assistant_stress_v14.py`: component, SSE, real fault injection, multi-turn, and case-level concurrency runner.
- `backend/scripts/run_ai_assistant_index_chain_v14_1.py`: real cache-file and index implementation runner.

The active public contract is documented in `docs/ai_assistant_data_contract_v2.md`.
