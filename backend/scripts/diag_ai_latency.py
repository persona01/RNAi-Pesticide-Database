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
payload = {
    "messages": [
        {"role": "user", "content": "What is SIGS?"}
    ],
    "session_id": "diag-1",
}

# Warm up route/service/indexes to separate cold start from steady state.
_ = client.post('/api/ai/chat', json=payload)

times = []
for i in range(3):
    t0 = time.perf_counter()
    resp = client.post('/api/ai/chat', json=payload)
    dt = (time.perf_counter() - t0) * 1000
    data = resp.get_json(silent=True) or {}
    times.append(dt)
    print(f"run {i+1}: status={resp.status_code} total_ms={dt:.1f} total_agent_ms={data.get('metadata', {}).get('total_agent_ms')} timings={json.dumps(data.get('metadata', {}).get('timings_ms', {}), ensure_ascii=False)}")

print(f"avg_ms={statistics.mean(times):.1f} p50_ms={statistics.median(times):.1f}")
