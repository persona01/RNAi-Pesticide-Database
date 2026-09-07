"""Production probe: compare backend-direct vs proxy-front latency.

Usage:
    python scripts/diagnostics/ai_production_probe.py
    BACKEND_URL=http://host:5000 PROXY_URL=http://host:80 python scripts/diagnostics/ai_production_probe.py
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from sse_client import stream_ai_chat  # noqa: E402

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:5000").rstrip("/")
PROXY_URL = os.getenv("PROXY_URL", "").rstrip("/")
QUESTION = os.getenv("PROBE_QUESTION", "How many entries do we have in MIGS?")
SESSION_ID = os.getenv("PROBE_SESSION", "probe-1")
REPEAT = int(os.getenv("PROBE_REPEAT", "2"))

payload = {
    "messages": [{"role": "user", "content": QUESTION}],
    "session_id": SESSION_ID,
}


def probe_once(base_url, label):
    t0 = time.perf_counter()
    try:
        data = stream_ai_chat(payload["messages"], session_id=payload.get("session_id", ""), base_url=base_url, timeout=30)
        dt = round((time.perf_counter() - t0) * 1000, 1)
        meta = data.get("metadata") or {}
        timings = meta.get("timings_ms", {})
        db_break = meta.get("db_breakdown_ms")
        print(f"[{label}] wall_ms={dt} total_agent_ms={meta.get('total_agent_ms')} timings={json.dumps(timings)} db_breakdown={json.dumps(db_break)}")
        return dt
    except Exception as exc:
        dt = round((time.perf_counter() - t0) * 1000, 1)
        print(f"[{label}] ERROR after {dt}ms: {exc}")
        return dt


def main():
    print(f"Question: {QUESTION}")
    print(f"Backend:  {BACKEND_URL}")
    print(f"Proxy:    {PROXY_URL or '(not set)'}")
    print()

    for run in range(1, REPEAT + 1):
        print(f"--- run {run} ---")
        probe_once(BACKEND_URL, "backend_direct")
        if PROXY_URL:
            probe_once(PROXY_URL, "proxy_front")
        print()

    if PROXY_URL:
        print("If proxy_front wall_ms >> backend_direct wall_ms, the proxy layer is adding latency.")
    else:
        print("Set PROXY_URL to compare proxy vs direct backend latency.")


if __name__ == "__main__":
    main()
