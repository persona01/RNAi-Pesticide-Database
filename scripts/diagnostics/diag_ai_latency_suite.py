import time
import json
import os
import sys
import statistics
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
SCRIPT_DIR = str(Path(__file__).resolve().parent)
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from sse_client import stream_ai_chat  # noqa: E402

BASE_URL = os.environ.get("AI_BASE_URL", "http://localhost:5000")

questions = [
    ("simple", "What is SIGS?"),
    ("count_db", "How many entries do we have in MIGS?"),
    ("filter_db", "Show me the HIGS records with High efficiency."),
    ("concept", "How is VIGS different from HIGS?"),
]

for kind, q in questions:
    messages = [{"role": "user", "content": q}]
    times = []
    for i in range(2):
        t0 = time.perf_counter()
        try:
            data = stream_ai_chat(messages, session_id=f"diag-{kind}-{i+1}", base_url=BASE_URL, timeout=60)
            dt = (time.perf_counter() - t0) * 1000
            meta = data.get("metadata") or {}
            times.append(dt)
            db_break = meta.get("db_breakdown_ms")
            print(f"{kind} run {i+1}: total_ms={dt:.1f} total_agent_ms={meta.get('total_agent_ms')} timings={json.dumps(meta.get('timings_ms', {}), ensure_ascii=False)} db_breakdown={json.dumps(db_break, ensure_ascii=False)}")
        except Exception as exc:
            dt = (time.perf_counter() - t0) * 1000
            times.append(dt)
            print(f"{kind} run {i+1}: ERROR after {dt:.1f}ms: {exc}")
    if times:
        print(f"{kind}: avg_ms={statistics.mean(times):.1f} p50_ms={statistics.median(times):.1f}")
    print('---')
