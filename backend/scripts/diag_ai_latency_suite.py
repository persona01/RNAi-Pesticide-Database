import time
import json
import os
import sys
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import app

client = app.test_client()
questions = [
    ("simple", "What is SIGS?"),
    ("count_db", "How many entries do we have in MIGS?"),
    ("filter_db", "Show me the HIGS records with High efficiency."),
    ("concept", "How is VIGS different from HIGS?"),
]

for kind, q in questions:
    payload = {"messages": [{"role": "user", "content": q}], "session_id": f"diag-{kind}"}
    times = []
    for i in range(2):
        t0 = time.perf_counter()
        resp = client.post('/api/ai/chat', json=payload)
        dt = (time.perf_counter() - t0) * 1000
        data = resp.get_json(silent=True) or {}
        meta = data.get("metadata") or {}
        times.append(dt)
        db_break = meta.get("db_breakdown_ms")
        print(f"{kind} run {i+1}: status={resp.status_code} total_ms={dt:.1f} total_agent_ms={meta.get('total_agent_ms')} timings={json.dumps(meta.get('timings_ms', {}), ensure_ascii=False)} db_breakdown={json.dumps(db_break, ensure_ascii=False)}")
    print(f"{kind}: avg_ms={statistics.mean(times):.1f} p50_ms={statistics.median(times):.1f}")
    print('---')
