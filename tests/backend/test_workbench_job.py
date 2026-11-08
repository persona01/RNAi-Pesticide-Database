"""Workbench report job: queue, claim, progress and cancellation.

The report no longer travels over one HTTP connection. These tests pin the
queue contract (repository), the HTTP boundary (routes) and the worker loop.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from flask import Flask

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from api import ai_workbench_routes
from backend_operator.ai_workbench_repository import RepositoryConflict, WorkbenchRepository
from workers import report_worker

OWNER = "reader-owner"
WID, RID = str(uuid4()), str(uuid4())


class ScriptedConnection:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.commit = Mock()
        self.rollback = Mock()
        self.close = Mock()

    def execute(self, query, params=None):
        self.calls.append((" ".join(query.split()), params))
        assert self.responses, f"Unexpected query: {query}"
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(fetchone=lambda: result, fetchall=lambda: result)


def workspace_row():
    return dict(id=UUID(WID), owner_session_id=OWNER, revision=1, state_json={})


def report_row(status="pending", **changes):
    row = dict(id=UUID(RID), workspace_id=UUID(WID), status=status, input_snapshot_json={},
               result_json=None, error_json=None, created_at=None, started_at=None,
               deadline_at=None, finished_at=None, run_requested_at=None,
               cancel_requested=False, stage=None, stage_detail=None, heartbeat_at=None, worker_id=None)
    row.update(changes)
    return row


def repository(*responses):
    conn = ScriptedConnection(*responses)
    return WorkbenchRepository(conn_factory=Mock(return_value=conn)), conn


def test_cancel_pending_report_terminates_it_without_starting_it():
    repo, conn = repository(workspace_row(), None, report_row("pending"),
                            report_row("cancelled", finished_at="2026-10-26T00:00:00+00:00"))
    result = repo.request_cancel(OWNER, WID, RID)
    assert result["status"] == "cancelled"
    update = [sql for sql, _ in conn.calls if sql.startswith("UPDATE ai_analysis_reports")][-1]
    assert "status = 'cancelled'" in update
    conn.commit.assert_called_once_with()
    conn.close.assert_called_once_with()


def test_cancel_running_report_only_sets_the_flag():
    repo, conn = repository(workspace_row(), None, report_row("running"),
                            report_row("running", cancel_requested=True))
    result = repo.request_cancel(OWNER, WID, RID)
    assert result["cancel_requested"] is True
    update = [sql for sql, _ in conn.calls if sql.startswith("UPDATE ai_analysis_reports")][-1]
    assert "cancel_requested = TRUE" in update
    assert "status = 'cancelled'" not in update


def test_cancel_terminal_report_is_idempotent():
    repo, conn = repository(workspace_row(), None, report_row("completed"))
    result = repo.request_cancel(OWNER, WID, RID)
    assert result["status"] == "completed"
    # Only the deadline-recovery update may run; a terminal report is untouched.
    assert not [sql for sql, _ in conn.calls
                if "status = 'cancelled'" in sql or "cancel_requested = TRUE" in sql]


def test_request_run_is_rejected_for_a_terminal_report():
    repo, _ = repository(workspace_row(), None, report_row("failed"))
    with pytest.raises(RepositoryConflict):
        repo.request_run(OWNER, WID, RID)


@pytest.mark.parametrize("seconds", [0, 601, True, 1.5])
def test_claim_validates_the_deadline(seconds):
    repo = WorkbenchRepository(conn_factory=Mock())
    with pytest.raises(ValueError):
        repo.claim_next_report("worker-1", seconds)


def test_claim_requires_a_worker_id():
    repo = WorkbenchRepository(conn_factory=Mock())
    with pytest.raises(ValueError):
        repo.claim_next_report("  ")


def test_claim_marks_the_report_running_and_starts_the_deadline_at_claim_time():
    claimed = report_row("running", heartbeat_at="2026-10-26T00:00:00+00:00",
                         deadline_at="2026-10-26T00:10:00+00:00", worker_id="worker-1",
                         stage="starting")
    repo, conn = repository({"id": UUID(RID), "owner_session_id": OWNER}, claimed)
    result = repo.claim_next_report("worker-1", 600)
    assert result["status"] == "running"
    assert result["owner_session_id"] == OWNER
    assert result["worker_id"] == "worker-1"
    claim_sql, params = conn.calls[-1]
    assert "FOR UPDATE OF r, w SKIP LOCKED" in conn.calls[0][0]
    assert "deadline_at = statement_timestamp()" in claim_sql
    assert params[:2] == (600, "worker-1")


def test_claim_returns_none_when_the_queue_is_empty():
    repo, conn = repository(None)
    assert repo.claim_next_report("worker-1") is None
    conn.commit.assert_called_once_with()


def test_expire_stale_runs_only_touches_running_rows_past_the_timeout():
    repo, conn = repository(None)
    repo.expire_stale_runs(90)
    sql, params = conn.calls[0]
    assert "status = 'interrupted'" in sql
    assert "COALESCE(heartbeat_at, started_at)" in sql
    assert params == (90,)


# --- HTTP boundary -----------------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    service = SimpleNamespace(
        request_run=Mock(return_value={"id": "r1", "status": "pending", "stage": "", "queue_position": 1}),
        cancel_run=Mock(return_value={"id": "r1", "status": "running", "cancel_requested": True}),
        queue_status=Mock(return_value={"workers_alive": 0, "queued": 2, "running": 0,
                                        "oldest_queue_seconds": 400}),
    )
    monkeypatch.setattr(ai_workbench_routes, "get_workbench_service", lambda: service)
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(ai_workbench_routes.ai_workbench_bp, url_prefix="/api/ai")
    return app.test_client(), service


def test_run_endpoint_queues_and_returns_202(client):
    http, service = client
    response = http.post("/api/ai/workspaces/w1/reports/r1/run", headers={"X-AI-Article-Search-Session": OWNER})
    assert response.status_code == 202
    assert response.get_json()["report_id"] == "r1"
    assert response.get_json()["queue_position"] == 1
    service.request_run.assert_called_once_with(OWNER, "w1", "r1")


def test_cancel_endpoint_returns_202(client):
    http, service = client
    response = http.post("/api/ai/workspaces/w1/reports/r1/cancel", headers={"X-AI-Article-Search-Session": OWNER})
    assert response.status_code == 202
    assert response.get_json()["cancel_requested"] is True
    service.cancel_run.assert_called_once_with(OWNER, "w1", "r1")


def test_run_endpoint_requires_the_reader_session(client):
    http, service = client
    assert http.post("/api/ai/workspaces/w1/reports/r1/run").status_code == 400
    service.request_run.assert_not_called()


# --- worker ------------------------------------------------------------------

def _run_service():
    context = SimpleNamespace(snapshot=SimpleNamespace(question="frozen question"),
                              gate_key="gate-key", report_id="r1", deadline_at=None)
    return SimpleNamespace(
        resume_run=Mock(return_value=context),
        record_progress=Mock(),
        cancel_requested=Mock(return_value=False),
        fail_run=Mock(),
    ), context


def test_worker_runs_the_pipeline_with_the_claimed_context(monkeypatch):
    service, context = _run_service()
    captured = {}

    def stream(*args, **kwargs):
        captured["session_key"] = args[1]
        captured["kwargs"] = kwargs
        yield {"type": "result", "data": object()}

    monkeypatch.setattr(report_worker, "get_ai_response_stream", stream)
    report_worker.run_report(service, {"id": "r1", "workspace_id": "w1", "owner_session_id": OWNER}, "worker-1")

    assert captured["session_key"] == "gate-key"
    assert captured["kwargs"]["analysis_context"] is context
    assert captured["kwargs"]["cancel_event"] is not None
    service.resume_run.assert_called_once()
    service.fail_run.assert_not_called()


def test_worker_marks_the_report_failed_when_inputs_are_gone(monkeypatch):
    service, _ = _run_service()
    service.resume_run.side_effect = RuntimeError("snapshot is gone")
    monkeypatch.setattr(report_worker, "get_ai_response_stream", Mock(side_effect=AssertionError("must not run")))
    report_worker.run_report(service, {"id": "r1", "workspace_id": "w1", "owner_session_id": OWNER}, "worker-1")
    service.fail_run.assert_called_once()
    assert service.fail_run.call_args.kwargs["status"] == "failed"


# --- worker liveness and queue supervision -----------------------------------

def test_worker_heartbeat_is_an_upsert():
    repo, conn = repository(None)
    repo.touch_worker_heartbeat("w1")
    sql, params = conn.calls[0]
    assert "INSERT INTO ai_report_worker_heartbeat" in sql
    assert "ON CONFLICT (worker_id) DO UPDATE" in sql
    assert params == ("w1",)


def test_worker_heartbeat_requires_an_id():
    repo = WorkbenchRepository(conn_factory=Mock())
    with pytest.raises(ValueError):
        repo.touch_worker_heartbeat("  ")


def test_active_workers_filters_by_window():
    repo, conn = repository([{"worker_id": "a"}, {"worker_id": "b"}])
    assert repo.active_workers(120) == ["a", "b"]
    sql, params = conn.calls[0]
    assert "INTERVAL '1 second'" in sql
    assert params == (120,)


def test_orphan_runs_need_a_dead_worker_and_a_stale_row():
    repo, conn = repository([{"id": UUID(RID)}])
    assert repo.expire_orphan_runs(120, 90) == 1
    sql, params = conn.calls[0]
    assert "worker_id NOT IN" in sql and "ai_report_worker_heartbeat" in sql
    assert "status = 'interrupted'" in sql
    assert params == (120, 90)


def test_queued_reports_fail_only_without_any_live_worker():
    repo, conn = repository([{"id": UUID(RID)}, {"id": UUID(RID)}])
    assert repo.expire_queued_without_worker(300, 120) == 2
    sql, params = conn.calls[0]
    assert "'no_worker'" in sql and "NOT EXISTS" in sql
    assert params == (300, 120)


def test_queue_status_maps_counts():
    repo, conn = repository({"queued": 3, "running": 1, "workers_alive": 2,
                             "oldest_queue_seconds": 61.7})
    assert repo.queue_status() == {"workers_alive": 2, "queued": 3, "running": 1,
                                   "oldest_queue_seconds": 61}
    assert conn.calls[0][1] == (120,)


def test_status_endpoint_reports_queue_and_workers(client):
    http, service = client
    response = http.get("/api/ai/status", headers={"X-AI-Article-Search-Session": OWNER})
    assert response.status_code == 200
    assert response.get_json()["workers_alive"] == 0
    assert response.get_json()["queued"] == 2
    service.queue_status.assert_called_once_with()


def test_sweeper_skips_the_dead_queue_while_a_worker_is_alive():
    from workers import report_sweeper

    service = SimpleNamespace(
        expire_orphan_runs=Mock(return_value=0),
        prune_worker_heartbeats=Mock(return_value=0),
        active_workers=Mock(return_value=["w1"]),
        expire_queued_without_worker=Mock(return_value=0),
    )
    assert report_sweeper.sweep_once(service) == (0, 0)
    service.expire_queued_without_worker.assert_not_called()

    service.active_workers.return_value = []
    service.expire_queued_without_worker.return_value = 2
    assert report_sweeper.sweep_once(service) == (0, 2)
    service.expire_queued_without_worker.assert_called_once_with(300, 120)


def test_sweeper_waits_out_a_restart_before_failing_the_queue():
    from workers import report_sweeper

    service = SimpleNamespace(
        expire_orphan_runs=Mock(return_value=0),
        prune_worker_heartbeats=Mock(return_value=0),
        active_workers=Mock(return_value=[]),
        expire_queued_without_worker=Mock(return_value=5),
    )
    # Supervisor starts the sweeper before any worker has heartbeated.
    assert report_sweeper.sweep_once(service, 0) == (0, 0)
    service.expire_queued_without_worker.assert_not_called()

    assert report_sweeper.sweep_once(service, report_sweeper.STARTUP_GRACE_SECONDS) == (0, 5)


def test_heartbeat_pruning_deletes_only_old_rows():
    repo, conn = repository([{"worker_id": "old"}])
    assert repo.prune_worker_heartbeats(86400) == 1
    sql, params = conn.calls[0]
    assert "DELETE FROM ai_report_worker_heartbeat" in sql
    assert params == (86400,)


def test_schema_bootstrap_skips_while_another_process_holds_the_lock(monkeypatch):
    from workers import schema_bootstrap

    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"locked": False}
    ensure = Mock()
    monkeypatch.setattr(schema_bootstrap, "get_db", lambda: conn)
    monkeypatch.setattr(schema_bootstrap, "ensure_ai_workbench_schema", ensure)

    assert schema_bootstrap.ensure_report_schema() is False
    ensure.assert_not_called()
    conn.close.assert_called_once_with()


def test_schema_bootstrap_applies_and_unlocks_when_it_owns_the_lock(monkeypatch):
    from workers import schema_bootstrap

    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"locked": True}
    ensure = Mock()
    monkeypatch.setattr(schema_bootstrap, "get_db", lambda: conn)
    monkeypatch.setattr(schema_bootstrap, "ensure_ai_workbench_schema", ensure)

    assert schema_bootstrap.ensure_report_schema() is True
    ensure.assert_called_once_with(conn)
    assert "pg_advisory_unlock" in conn.execute.call_args_list[-1].args[0]
