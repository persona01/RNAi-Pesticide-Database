"""Background worker for AI Workbench analysis reports.

A report is queued by ``POST /api/ai/workspaces/<ws>/reports/<id>/run`` and
claimed here, so the HTTP request never stays open for the length of a model
run. Progress and cancellation travel through the report row:
``stage``/``stage_detail``/``heartbeat_at`` are written while it runs, and
``cancel_requested`` is polled so a dropped connection cannot cancel by itself.

Terminal state is owned by ``services.ai_service._run_workbench_pipeline``
(completed/failed/interrupted/cancelled). Crash recovery belongs to the separate
``workers.report_sweeper`` process: this worker only proves it is alive, so the
sweeper can tell "busy" from "dead".
"""

import logging
import os
import socket
import sys
import threading
import time
from datetime import datetime, timezone

sys_path_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if sys_path_root not in sys.path:
    sys.path.insert(0, sys_path_root)

from backend_operator.ai_workbench_repository import RepositoryConflict  # noqa: E402
from services.ai_service import get_ai_response_stream  # noqa: E402
from services.data_exposure_policy import safe_error_message  # noqa: E402
from services.workbench.service import get_workbench_service  # noqa: E402
from workers.schema_bootstrap import ensure_report_schema  # noqa: E402

LOG = logging.getLogger("report-worker")

IDLE_SLEEP_SECONDS = 2
HEARTBEAT_SECONDS = 10
WORKER_HEARTBEAT_SECONDS = 10
PROGRESS_WRITE_SECONDS = 1.0
DETAIL_LIMIT = 500


def _worker_heartbeat_loop(service, worker_id, stop_event):
    """Prove this process is alive; the sweeper uses it to separate busy from dead."""
    while not stop_event.wait(WORKER_HEARTBEAT_SECONDS):
        try:
            service.touch_worker_heartbeat(worker_id)
        except Exception:
            LOG.exception("could not refresh worker heartbeat")


def _status_emitter(service, report_id, worker_id):
    """Coalesce pipeline status events into at most one row update per second."""
    state = {"at": 0.0, "status": None}

    def emit(status, detail=""):
        now = time.monotonic()
        text = str(status or "")
        if text == state["status"] and now - state["at"] < PROGRESS_WRITE_SECONDS:
            return
        state["at"] = now
        state["status"] = text
        try:
            service.record_progress(
                report_id,
                stage=text[:120] or None,
                detail=str(detail or "")[:DETAIL_LIMIT] or None,
                worker_id=worker_id,
            )
        except Exception:
            LOG.exception("could not persist progress for report %s", report_id)

    return emit


def _watch_run(service, report_id, worker_id, cancel_event, stop_event, deadline_at=None):
    """Heartbeat, observe cancellation, and enforce the report deadline."""
    while not stop_event.wait(HEARTBEAT_SECONDS):
        try:
            service.record_progress(report_id, worker_id=worker_id)
            if deadline_at is not None and datetime.now(timezone.utc) >= deadline_at:
                cancel_event.set()
                return
            if service.cancel_requested(report_id):
                cancel_event.set()
                return
        except Exception:
            LOG.exception("heartbeat failed for report %s", report_id)


def run_report(service, row, worker_id):
    report_id = row["id"]
    owner = row["owner_session_id"]
    workspace_id = row["workspace_id"]
    try:
        context = service.resume_run(row, owner)
    except Exception as exc:
        LOG.exception("report %s could not be prepared", report_id)
        service.fail_run(owner, workspace_id, report_id, status="failed", error={
            "code": "REPORT_PREPARE_FAILED",
            "message": safe_error_message(exc, "Report inputs are no longer available."),
        })
        return

    cancel_event = threading.Event()
    stop_event = threading.Event()
    emit = _status_emitter(service, report_id, worker_id)
    watcher = threading.Thread(
        target=_watch_run,
        args=(service, report_id, worker_id, cancel_event, stop_event, context.deadline_at),
        name=f"report-watch-{report_id}",
        daemon=True,
    )
    watcher.start()
    started = time.perf_counter()
    try:
        for _event in get_ai_response_stream(
            [{"role": "user", "content": context.snapshot.question or ""}],
            context.gate_key,
            False,
            request_id=context.report_id,
            emit_status=emit,
            cancel_event=cancel_event,
            analysis_context=context,
        ):
            pass
    except Exception as exc:
        # The pipeline persists its own terminal state. This only covers a
        # failure before it could do so, so the row does not stay "running"
        # until the heartbeat sweeper notices.
        LOG.exception("report %s failed", report_id)
        service.fail_run(owner, workspace_id, report_id, status="failed", error={
            "code": "REPORT_WORKER_FAILED",
            "message": safe_error_message(exc, "Report generation failed."),
        })
    finally:
        stop_event.set()
        watcher.join(timeout=1)
        LOG.info("report %s finished in %.1fs", report_id, time.perf_counter() - started)


def run_forever():
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    ensure_report_schema()
    service = get_workbench_service()
    stop_heartbeat = threading.Event()
    try:
        service.touch_worker_heartbeat(worker_id)
    except Exception:
        LOG.exception("could not publish the first worker heartbeat")
    heartbeat = threading.Thread(
        target=_worker_heartbeat_loop,
        args=(service, worker_id, stop_heartbeat),
        name="report-worker-heartbeat",
        daemon=True,
    )
    heartbeat.start()
    print(f"[report-worker] started {worker_id}", flush=True)
    try:
        while True:
            try:
                row = service.claim_one(worker_id)
            except RepositoryConflict:
                time.sleep(1)
                continue
            except Exception:
                LOG.exception("report claim failed")
                time.sleep(IDLE_SLEEP_SECONDS)
                continue
            if row is None:
                time.sleep(IDLE_SLEEP_SECONDS)
                continue
            print(f"[report-worker] processing report {row['id']}", flush=True)
            try:
                run_report(service, row, worker_id)
            except Exception:
                # One bad report must never kill the worker loop; supervisor would
                # restart the process and the remaining queue would stall.
                LOG.exception("report %s crashed the worker", row.get("id"))
    finally:
        stop_heartbeat.set()
        heartbeat.join(timeout=1)


_worker_thread = None
_worker_lock = threading.Lock()


def start_background_worker():
    """Run the claim loop inside a process that already serves HTTP.

    Production supervises this module as its own program. The Flask development
    entrypoint (``python app.py``) replaces supervisord entirely, so without
    this the queue has no consumer and every report waits forever.
    """
    global _worker_thread
    with _worker_lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return _worker_thread
        _worker_thread = threading.Thread(target=run_forever, name="report-worker", daemon=True)
        _worker_thread.start()
        return _worker_thread


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    run_forever()
