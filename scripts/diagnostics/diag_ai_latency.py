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

payload_messages = [
    {"role": "user", "content": "What is SIGS?"}
]

# Warm up
try:
    _ = stream_ai_chat(payload_messages, session_id="diag-warmup", base_url=BASE_URL, timeout=60)
except Exception as exc:
    print(f"Warmup failed: {exc}")

times = []
for i in range(3):
    t0 = time.perf_counter()
    try:
        data = stream_ai_chat(payload_messages, session_id=f"diag-{i+1}", base_url=BASE_URL, timeout=60)
        dt = (time.perf_counter() - t0) * 1000
        times.append(dt)
        meta = data.get("metadata") or {}
        print(f"run {i+1}: total_ms={dt:.1f} total_agent_ms={meta.get('total_agent_ms')} timings={json.dumps(meta.get('timings_ms', {}), ensure_ascii=False)}")
    except Exception as exc:
        dt = (time.perf_counter() - t0) * 1000
        times.append(dt)
        print(f"run {i+1}: ERROR after {dt:.1f}ms: {exc}")

if times:
    print(f"avg_ms={statistics.mean(times):.1f} p50_ms={statistics.median(times):.1f}")
