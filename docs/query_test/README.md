# AI Assistant Test Assets

## Active AI Assistant suites

- `ai_assistant_v16_evidence_cases_v1.json`: canonical AI Assistant evidence cases.
- `ai_assistant_v16_5_human_cases_v1.json`: human-style cases, including tool-scheduling group F.
- `ai_assistant_v16_6_router_cases_v1.json`: archived router diagnostic set; retained as historical data and not used by the current runtime.
- `ai_assistant_evidence_smoke_cases_v16.json`: smoke subset.
- `v16_*.json` and `v16_*.jsonl`: historical SSE reports and checkpoints (file names keep the old prefix; they are records, not inputs).

## Active runners

```powershell
python tools\evaluation\assistant\run_ai_assistant_evidence.py --help
python tools\evaluation\assistant\run_ai_assistant_evidence.py --cases docs\query_test\ai_assistant_evidence_smoke_cases_v16.json --entry live --help
```

V14/V15 runners, cases, and historical reports were removed when the runtime was consolidated onto the AI Assistant evidence workflow.
