# AI Assistant Test Assets

## Active V16 suites

- `ai_assistant_v16_evidence_cases_v1.json`: canonical V16 evidence cases.
- `ai_assistant_v16_5_human_cases_v1.json`: human-style V16.5 cases, including tool-scheduling group F.
- `ai_assistant_v16_6_router_cases_v1.json`: archived V16.6 router diagnostic set; retained as historical data and not used by the current runtime.
- `ai_assistant_evidence_smoke_cases_v16.json`: V16 smoke subset.
- `v16_*.json` and `v16_*.jsonl`: recent V16/V16.5 SSE reports and checkpoints.

## Active runners

```powershell
python tools\evaluation\assistant\run_ai_assistant_evidence_v16.py --help
python tools\evaluation\assistant\run_ai_assistant_evidence_v16.py --cases docs\query_test\ai_assistant_evidence_smoke_cases_v16.json --entry live --help
```

V14/V15 runners, cases, and historical reports were removed when the runtime was consolidated onto the V16 evidence workflow.
