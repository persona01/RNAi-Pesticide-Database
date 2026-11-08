"""Supervise the report queue from outside the workers.

Two failure modes have no other owner:

* a worker died mid-run, leaving a report ``running`` with nothing behind it;
* no worker is running at all, so queued reports wait forever while the UI shows
  "queued".

The sweep must not live inside the report worker: that process is exactly what
disappears in the first failure mode. It runs as its own supervised program with
a fixed cadence, and every statement is idempotent so a restart is harmless.
"""

import logging
import os
import sys
import threading
import time

sys_path_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if sys_path_root not in sys.path:
    sys.path.insert(0, sys_path_root)

from services.workbench.service import get_workbench_service  # noqa: E402
from workers.schema_bootstrap import ensure_report_schema  # noqa: E402

LOG = logging.getLogger("report-sweeper")

SWEEP_SECONDS = 30
WORKER_WINDOW_SECONDS = 120
RUN_HEARTBEAT_SECONDS = 90
QUEUE_STALE_SECONDS = 300
# Supervisor starts this program before report-worker, so the first sweeps run
# while no worker has written a heartbeat yet. Failing the queue then would
# destroy reports that a deploy merely interrupted for a few seconds.
STARTUP_GRACE_SECONDS = 120
HEARTBEAT_RETENTION_SECONDS = 86400


def sweep_once(service, uptime_seconds=STARTUP_GRACE_SECONDS):
    """Return (orphan_runs, dead_queue) counts; safe to call repeatedly."""
    orphans = service.expire_orphan_runs(WORKER_WINDOW_SECONDS, RUN_HEARTBEAT_SECONDS)
    service.prune_worker_heartbeats(HEARTBEAT_RETENTION_SECONDS)
    dead_queue = 0
    if uptime_seconds >= STARTUP_GRACE_SECONDS and not service.active_workers(WORKER_WINDOW_SECONDS):
        dead_queue = service.expire_queued_without_worker(QUEUE_STALE_SECONDS, WORKER_WINDOW_SECONDS)
    return orphans, dead_queue


def run_forever():
    ensure_report_schema()
    service = get_workbench_service()
    started = time.monotonic()
    print("[report-sweeper] started", flush=True)
    while True:
        try:
            orphans, dead_queue = sweep_once(service, time.monotonic() - started)
            if orphans:
                print(f"[report-sweeper] interrupted {orphans} orphan run(s)", flush=True)
            if dead_queue:
                print(f"[report-sweeper] failed {dead_queue} queued report(s) without a worker", flush=True)
        except Exception:
            LOG.exception("report sweep failed")
        time.sleep(SWEEP_SECONDS)


_sweeper_thread = None
_sweeper_lock = threading.Lock()


def start_background_sweeper():
    """Run the sweep loop inside a process that already serves HTTP.

    Supervised deployments run this module as its own program; the Flask
    development entrypoint replaces supervisord, so it is started here instead.
    Without it a queue with no worker is never failed and keeps showing as queued.
    """
    global _sweeper_thread
    with _sweeper_lock:
        if _sweeper_thread is not None and _sweeper_thread.is_alive():
            return _sweeper_thread
        _sweeper_thread = threading.Thread(target=run_forever, name="report-sweeper", daemon=True)
        _sweeper_thread.start()
        return _sweeper_thread


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if "--once" in sys.argv:
        ensure_report_schema()
        print(sweep_once(get_workbench_service()))
    else:
        run_forever()
