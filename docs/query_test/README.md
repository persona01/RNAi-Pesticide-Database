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
- `backend/scripts/run_ai_assistant_stress_v14.py`: component, SSE, real fault injection, multi-turn, and case-level concurrency runner.
- `backend/scripts/run_ai_assistant_index_chain_v14_1.py`: real cache-file and index implementation runner.

The active public contract is documented in `docs/ai_assistant_data_contract_v2.md`.
