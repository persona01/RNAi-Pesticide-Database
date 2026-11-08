"""Opt-in PostgreSQL semantics in a private schema, always rolled back.

Run through scripts/testing/test_router.py --group-id workbench_postgres.
Repository calls use savepoints, never commit the outer transaction. These
tests cover sequential conflicts and the real unique index, not interconnection
races: another connection cannot see this uncommitted schema or its rows.
"""
from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import sys
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from backend_operator.ai_workbench_repository import (
    RepositoryConflict, WorkbenchRepository, ensure_ai_workbench_schema,
)

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_WORKBENCH_POSTGRES_TESTS") != "1",
    reason="requires RUN_WORKBENCH_POSTGRES_TESTS=1 for isolated PostgreSQL tests",
)
OWNER = "test-workbench-owner"


class SavepointConnection:
    """Adapt repository transaction ownership without committing fixture DDL."""
    def __init__(self, connection):
        self.connection = connection
        self.active = True
        connection.execute("SAVEPOINT repository_call")

    def execute(self, query, params=None):
        return self.connection.execute(query, params)

    def commit(self):
        self.connection.execute("RELEASE SAVEPOINT repository_call")
        self.active = False

    def rollback(self):
        self.connection.execute("ROLLBACK TO SAVEPOINT repository_call")
        self.connection.execute("RELEASE SAVEPOINT repository_call")
        self.active = False

    def close(self):
        if self.active:
            self.rollback()


@pytest.fixture(scope="module")
def isolated_database():
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row
    from runtime_env import load_backend_env

    load_backend_env()
    kwargs = dict(connect_timeout=5, row_factory=dict_row,
                  options="-c statement_timeout=20000 -c lock_timeout=5000")
    dsn = os.getenv("POSTGRES_DSN", "").strip()
    if not dsn:
        kwargs.update(host=os.getenv("POSTGRES_HOST", "postgres"),
                      port=os.getenv("POSTGRES_PORT", "5432"),
                      dbname=os.getenv("POSTGRES_DB", "rnai_prod"),
                      user=os.getenv("POSTGRES_USER", "rnai_app"),
                      password=os.getenv("POSTGRES_PASSWORD", ""))
    connection = None
    try:
        connection = psycopg.connect(dsn, **kwargs)
    except psycopg.OperationalError:
        pass
    if connection is None:
        # Fail outside the handler so pytest cannot print the driver exception
        # context, which may contain a DSN or connection secrets.
        pytest.fail("Configured PostgreSQL unavailable; no database tests executed", pytrace=False)
    schema = "test_workbench_" + uuid4().hex
    try:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        connection.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
        assert connection.execute("SELECT current_schema() AS name").fetchone()["name"] == schema
        ensure_ai_workbench_schema(connection)
        ensure_ai_workbench_schema(connection)
        yield connection
    finally:
        try:
            connection.rollback()
            assert connection.execute(
                "SELECT count(*) AS count FROM pg_namespace WHERE nspname = %s", (schema,)
            ).fetchone()["count"] == 0
        finally:
            connection.rollback()
            connection.close()


@pytest.fixture
def repo(isolated_database):
    isolated_database.execute("SAVEPOINT test_case")
    try:
        yield WorkbenchRepository(conn_factory=lambda: SavepointConnection(isolated_database))
    finally:
        isolated_database.execute("ROLLBACK TO SAVEPOINT test_case")
        isolated_database.execute("RELEASE SAVEPOINT test_case")


def workspace(repo):
    return repo.create_workspace(OWNER, "RNA 中文", {"materials": [{"text": "AUGC"}]})


def test_network_analysis_is_owner_scoped_immutable_and_separate_from_report(repo):
    saved = workspace(repo)
    created = repo.create_report(OWNER, saved['id'], saved['revision'], snapshot(saved))
    rid = created['id']
    repo.start_report(OWNER, saved['id'], rid)
    original = {'report': {'marker': 'original'}}
    repo.finish_report(OWNER, saved['id'], rid, 'completed', result=original)
    digest = 'a' * 64
    result = {'model_status': 'completed', 'comparisons': [{'value': 60, 'source': 'sigs:1'}]}
    assert repo.network_analysis('other-owner', saved['id'], rid, digest, result) is None
    assert repo.network_analysis(OWNER, saved['id'], rid, digest) is None
    assert repo.network_analysis(OWNER, saved['id'], rid, digest, result) == result
    assert repo.network_analysis(OWNER, saved['id'], rid, digest, {'overwritten': True}) == result
    assert repo.network_analysis(OWNER, saved['id'], rid, 'b' * 64) is None
    assert repo.get_report(OWNER, saved['id'], rid)['report'] == original


def test_schema_repairs_a_workspace_table_created_without_revision(isolated_database):
    """A table from a manual/first-generation deployment converges in place."""
    conn = isolated_database
    conn.execute("SAVEPOINT legacy_schema")
    try:
        conn.execute("DROP TABLE ai_network_analyses")
        conn.execute("DROP TABLE ai_analysis_reports")
        conn.execute("DROP TABLE ai_workspaces")
        conn.execute("""CREATE TABLE ai_workspaces (
            id UUID PRIMARY KEY, owner_session_id TEXT, title TEXT, state_json JSONB,
            created_at TIMESTAMPTZ DEFAULT now(), updated_at TIMESTAMPTZ DEFAULT now())""")
        ensure_ai_workbench_schema(conn)
        column = conn.execute("""SELECT is_nullable, column_default FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'ai_workspaces'
                AND column_name = 'revision'""").fetchone()
        assert column == {"is_nullable": "NO", "column_default": "1"}
        repo = WorkbenchRepository(conn_factory=lambda: SavepointConnection(conn))
        saved = repo.create_workspace(OWNER, "legacy", {})
        assert saved["revision"] == 1
    finally:
        conn.execute("ROLLBACK TO SAVEPOINT legacy_schema")
        conn.execute("RELEASE SAVEPOINT legacy_schema")


def test_reader_labels_survive_database_pagination_and_access_checks(isolated_database):
    from backend_operator.ai_reader_repository import get_entities_for_requester
    import json
    conn = isolated_database
    conn.execute('SAVEPOINT reader_label_test')
    try:
        conn.execute('''CREATE TABLE downstream_reference_submissions (
            id bigint PRIMARY KEY, session_id text, user_id bigint, status text, sha256 text,
            finished_at timestamptz, updated_at timestamptz, result_json jsonb)''')
        conn.execute('''CREATE TABLE downstream_reference_entries (
            submission_id bigint, entry_id text, rna_sequence text, sequence_status text, target_genes_json jsonb)''')
        conn.execute('''CREATE TABLE downstream_reference_evidence_variants (
            submission_id bigint, evidence_variant_id text, entry_id text, record_json jsonb)''')
        public = {'display_records': [{'evidence_variant_id': 'z', 'record_number': 1, 'display_label': '论文 · 001'},
                                      {'evidence_variant_id': 'a', 'record_number': 2, 'display_label': '论文 · 002'}]}
        conn.execute("INSERT INTO downstream_reference_submissions VALUES (1,%s,NULL,'done','sha',now(),now(),%s::jsonb)", (OWNER, json.dumps(public)))
        conn.execute("INSERT INTO downstream_reference_entries VALUES (1,'e','ACGT','reported_exact','[]')")
        conn.execute("INSERT INTO downstream_reference_evidence_variants VALUES (1,'a','e','{}'),(1,'z','e','{}')")
        assert get_entities_for_requester(conn, submission_id=1, session_id='other') is None
        first = get_entities_for_requester(conn, submission_id=1, session_id=OWNER, limit=1)
        second = get_entities_for_requester(conn, submission_id=1, session_id=OWNER, limit=1, offset=1)
        assert first['has_more'] and not second['has_more']
        assert first['rows'][0]['display_label'] == '论文 · 002'
        assert second['rows'][0]['display_label'] == '论文 · 001'
    finally:
        conn.execute('ROLLBACK TO SAVEPOINT reader_label_test')
        conn.execute('RELEASE SAVEPOINT reader_label_test')


def snapshot(saved, **changes):
    return dict(workspace_id=saved["id"], report_id=str(uuid4()),
                revision=saved["revision"], materials=[{"text": "AUGC"}]) | changes


def report(repo, saved):
    return repo.create_report(OWNER, saved["id"], saved["revision"], snapshot(saved))


def test_create_update_revision_conflict_and_owner_not_found(repo):
    saved = workspace(repo)
    wid = saved["id"]
    assert saved["revision"] == 1
    assert "owner_session_id" not in saved
    updated = repo.update_workspace(OWNER, wid, 1, "Revised", {"materials": []})
    assert updated["revision"] == 2 and updated["state"] == {"materials": []}
    with pytest.raises(RepositoryConflict):
        repo.update_workspace(OWNER, wid, 1, "Stale", {})
    assert repo.get_workspace(OWNER, wid) == updated
    item = report(repo, updated)
    # None is the repository's not-found contract, mapped to HTTP 404 upstream.
    assert repo.get_workspace("stranger", wid) is None
    assert repo.update_workspace("stranger", wid, -1, "No", object()) is None
    assert repo.create_report("stranger", wid, -1, object()) is None
    assert repo.get_report("stranger", wid, item["id"]) is None
    assert repo.list_reports("stranger", wid) is None
    assert repo.start_report("stranger", wid, item["id"]) is None
    assert repo.finish_report("stranger", wid, item["id"], "completed") is None
    assert repo.list_workspaces("stranger") == []
    assert repo.get_report(OWNER, wid, item["id"]) == item
    assert repo.get_workspace(OWNER, wid) == updated


def test_snapshot_binds_revision_workspace_and_inserted_report_id(repo):
    saved = workspace(repo)
    wid = saved["id"]
    frozen = snapshot(saved)
    item = repo.create_report(OWNER, wid, 1, frozen)
    assert item["id"] == frozen["report_id"]
    assert item["workspace_id"] == frozen["workspace_id"]
    assert item["input_snapshot"] == frozen
    repo.update_workspace(OWNER, wid, 1, "Edited", {"materials": []})
    assert repo.get_report(OWNER, wid, item["id"])["input_snapshot"] == frozen
    with pytest.raises(RepositoryConflict):
        repo.create_report(OWNER, wid, 1, snapshot(saved))
    for change, error in [({"revision": 1}, RepositoryConflict),
                          ({"workspace_id": str(uuid4())}, ValueError),
                          ({"report_id": "invalid"}, ValueError)]:
        with pytest.raises(error):
            repo.create_report(OWNER, wid, 2, snapshot(saved, revision=2) | change)
    other = workspace(repo)
    assert repo.get_report(OWNER, other["id"], item["id"]) is None
    assert len(repo.list_reports(OWNER, wid)) == 1


def test_start_duplicate_and_other_report_conflict_is_workspace_scoped(repo):
    saved = workspace(repo)
    first, second = report(repo, saved), report(repo, saved)
    running = repo.start_report(OWNER, saved["id"], first["id"], 60)
    assert running["status"] == "running"
    assert (datetime.fromisoformat(running["deadline_at"]) -
            datetime.fromisoformat(running["started_at"])).total_seconds() == 60
    for item in (first, second):
        with pytest.raises(RepositoryConflict):
            repo.start_report(OWNER, saved["id"], item["id"])
    assert repo.get_report(OWNER, saved["id"], second["id"])["status"] == "pending"
    other = workspace(repo)
    other_report = report(repo, other)
    assert repo.start_report(OWNER, other["id"], other_report["id"])["status"] == "running"


def test_unique_running_index_rejects_bypass_and_savepoint_recovers(repo, isolated_database):
    import psycopg

    saved = workspace(repo)
    first, second = report(repo, saved), report(repo, saved)
    repo.start_report(OWNER, saved["id"], first["id"])
    isolated_database.execute("SAVEPOINT index_probe")
    try:
        with pytest.raises(psycopg.errors.UniqueViolation) as exc:
            isolated_database.execute("""UPDATE ai_analysis_reports
                SET status = 'running', started_at = clock_timestamp(),
                    deadline_at = clock_timestamp() + INTERVAL '60 seconds'
                WHERE id = %s""", (second["id"],))
        assert exc.value.diag.constraint_name == "ai_analysis_reports_one_running"
    finally:
        isolated_database.execute("ROLLBACK TO SAVEPOINT index_probe")
        isolated_database.execute("RELEASE SAVEPOINT index_probe")
    assert repo.get_report(OWNER, saved["id"], second["id"])["status"] == "pending"


def test_completion_is_immutable_and_releases_workspace_slot(repo):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    with pytest.raises(RepositoryConflict):
        repo.finish_report(OWNER, wid, rid, "completed", result={"premature": True})
    repo.start_report(OWNER, wid, rid)
    completed = repo.finish_report(OWNER, wid, rid, "completed", result={"answer": "saved"})
    assert completed["status"] == "completed" and completed["finished_at"]
    assert completed["report"] == {"answer": "saved"}
    for status in ("completed", "failed", "cancelled", "interrupted"):
        with pytest.raises(RepositoryConflict):
            repo.finish_report(OWNER, wid, rid, status, result={"late": True})
        assert repo.get_report(OWNER, wid, rid) == completed
    next_report = report(repo, saved)
    assert repo.start_report(OWNER, wid, next_report["id"])["status"] == "running"


@pytest.mark.parametrize("trigger", ["get", "list", "finish", "start"])
def test_expired_run_is_interrupted_and_late_result_cannot_overwrite(repo, isolated_database, trigger):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    repo.start_report(OWNER, wid, rid)
    isolated_database.execute("""UPDATE ai_analysis_reports
        SET deadline_at = clock_timestamp() - INTERVAL '1 second' WHERE id = %s""", (rid,))
    if trigger == "get":
        repo.get_report(OWNER, wid, rid)
    elif trigger == "list":
        repo.list_reports(OWNER, wid)
    else:
        with pytest.raises(RepositoryConflict):
            if trigger == "finish":
                repo.finish_report(OWNER, wid, rid, "completed", result={"late": True})
            else:
                repo.start_report(OWNER, wid, rid)
    # Inspect directly before another read can itself perform expiration.
    stored = isolated_database.execute(
        "SELECT * FROM ai_analysis_reports WHERE id = %s", (rid,)).fetchone()
    assert stored["status"] == "interrupted" and stored["finished_at"]
    assert stored["result_json"] is None
    assert stored["error_json"]["code"] == "deadline_exceeded"
    interrupted = repo.get_report(OWNER, wid, rid)
    with pytest.raises(RepositoryConflict):
        repo.finish_report(OWNER, wid, rid, "completed", result={"late": True})
    assert repo.get_report(OWNER, wid, rid) == interrupted
    next_report = report(repo, saved)
    assert repo.start_report(OWNER, wid, next_report["id"])["status"] == "running"

# --- report job queue (HTTP -> worker hand-off) -----------------------------


def test_queue_request_is_idempotent_and_claim_starts_the_deadline(repo):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]

    first = repo.request_run(OWNER, wid, rid)
    assert first["status"] == "pending" and first["run_requested_at"]
    assert first["queue_position"] == 1
    again = repo.request_run(OWNER, wid, rid)
    assert again["run_requested_at"] == first["run_requested_at"]

    claimed = repo.claim_next_report("worker-1", 600)
    assert claimed["id"] == rid and claimed["status"] == "running"
    assert claimed["owner_session_id"] == OWNER
    assert claimed["worker_id"] == "worker-1" and claimed["stage"] == "starting"
    assert (datetime.fromisoformat(claimed["deadline_at"]) -
            datetime.fromisoformat(claimed["started_at"])).total_seconds() == 600
    assert repo.claim_next_report("worker-2") is None
    assert repo.request_run(OWNER, wid, rid)["status"] == "running"


def test_claim_serializes_one_running_report_per_workspace(repo):
    saved = workspace(repo)
    first, second = report(repo, saved), report(repo, saved)
    wid = saved["id"]
    repo.request_run(OWNER, wid, first["id"])
    queued = repo.request_run(OWNER, wid, second["id"])
    assert queued["queue_position"] == 2

    claimed = repo.claim_next_report("worker-1")
    assert claimed["id"] == first["id"]
    assert repo.claim_next_report("worker-2") is None
    repo.finish_report(OWNER, wid, claimed["id"], "completed", result={"ok": True})
    assert repo.claim_next_report("worker-2")["id"] == second["id"]


def test_cancel_pending_finishes_it_and_cancel_running_only_flags(repo):
    saved = workspace(repo)
    wid = saved["id"]
    pending = report(repo, saved)
    repo.request_run(OWNER, wid, pending["id"])
    cancelled = repo.request_cancel(OWNER, wid, pending["id"])
    assert cancelled["status"] == "cancelled" and cancelled["finished_at"]
    assert cancelled["run_requested_at"] is None
    assert repo.claim_next_report("worker-1") is None

    running = report(repo, saved)
    repo.start_report(OWNER, wid, running["id"])
    flagged = repo.request_cancel(OWNER, wid, running["id"])
    assert flagged["status"] == "running" and flagged["cancel_requested"] is True
    assert repo.cancel_requested(running["id"]) is True
    assert repo.get_report(OWNER, wid, running["id"])["status"] == "running"
    assert repo.finish_report(OWNER, wid, running["id"], "cancelled")["status"] == "cancelled"
    assert repo.request_cancel(OWNER, wid, running["id"])["status"] == "cancelled"


def test_progress_updates_the_heartbeat_and_stale_runs_expire(repo, isolated_database):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    repo.request_run(OWNER, wid, rid)
    repo.claim_next_report("worker-1")

    assert repo.update_progress(rid, stage="drafting", detail="collecting evidence",
                                worker_id="worker-1") is True
    stored = isolated_database.execute(
        "SELECT stage, stage_detail, heartbeat_at FROM ai_analysis_reports WHERE id = %s",
        (rid,)).fetchone()
    assert stored["stage"] == "drafting" and stored["stage_detail"] == "collecting evidence"
    assert stored["heartbeat_at"] is not None

    isolated_database.execute("""UPDATE ai_analysis_reports
        SET heartbeat_at = clock_timestamp() - INTERVAL '10 minutes' WHERE id = %s""", (rid,))
    repo.expire_stale_runs(90)
    expired = repo.get_report(OWNER, wid, rid)
    assert expired["status"] == "interrupted"
    assert expired["error"]["code"] == "heartbeat_lost"


def test_expire_stale_runs_keeps_a_live_report(repo):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    repo.request_run(OWNER, wid, rid)
    repo.claim_next_report("worker-1")
    repo.expire_stale_runs(90)
    assert repo.get_report(OWNER, wid, rid)["status"] == "running"


# --- worker liveness and queue supervision ---------------------------------


def test_worker_heartbeat_round_trip(repo, isolated_database):
    repo.touch_worker_heartbeat("w-live")
    assert repo.active_workers(120) == ["w-live"]
    repo.touch_worker_heartbeat("w-live")
    assert repo.active_workers(120) == ["w-live"]
    isolated_database.execute("""UPDATE ai_report_worker_heartbeat
        SET seen_at = clock_timestamp() - INTERVAL '10 minutes' WHERE worker_id = 'w-live'""")
    assert repo.active_workers(120) == []


def test_orphan_run_is_interrupted_only_when_its_worker_is_gone(repo, isolated_database):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    repo.request_run(OWNER, wid, rid)
    assert repo.claim_next_report("w-live")["id"] == rid
    repo.touch_worker_heartbeat("w-live")

    repo.expire_orphan_runs(120, 90)
    assert repo.get_report(OWNER, wid, rid)["status"] == "running"

    isolated_database.execute("""UPDATE ai_report_worker_heartbeat
        SET seen_at = clock_timestamp() - INTERVAL '10 minutes'""")
    isolated_database.execute("""UPDATE ai_analysis_reports
        SET heartbeat_at = clock_timestamp() - INTERVAL '10 minutes' WHERE id = %s""", (rid,))
    assert repo.expire_orphan_runs(120, 90) == 1
    stored = repo.get_report(OWNER, wid, rid)
    assert stored["status"] == "interrupted"
    assert stored["error"]["code"] == "worker_lost"


def test_queued_reports_fail_only_when_no_worker_is_alive(repo, isolated_database):
    saved = workspace(repo)
    item = report(repo, saved)
    wid, rid = saved["id"], item["id"]
    repo.request_run(OWNER, wid, rid)
    isolated_database.execute("""UPDATE ai_analysis_reports
        SET run_requested_at = clock_timestamp() - INTERVAL '10 minutes' WHERE id = %s""", (rid,))

    repo.touch_worker_heartbeat("w-live")
    assert repo.expire_queued_without_worker(300, 120) == 0

    isolated_database.execute("""UPDATE ai_report_worker_heartbeat
        SET seen_at = clock_timestamp() - INTERVAL '10 minutes'""")
    assert repo.expire_queued_without_worker(300, 120) == 1
    stored = repo.get_report(OWNER, wid, rid)
    assert stored["status"] == "failed"
    assert stored["error"]["code"] == "no_worker"
    assert stored["error"]["waited_seconds"] >= 600


def test_queue_status_counts_queue_and_workers(repo):
    saved = workspace(repo)
    item = report(repo, saved)
    repo.request_run(OWNER, saved["id"], item["id"])
    repo.touch_worker_heartbeat("w-live")
    status = repo.queue_status()
    assert status["queued"] == 1
    assert status["running"] == 0
    assert status["workers_alive"] == 1
    assert status["oldest_queue_seconds"] >= 0


def test_heartbeat_rows_are_pruned_after_retention(repo, isolated_database):
    repo.touch_worker_heartbeat("w-old")
    repo.touch_worker_heartbeat("w-new")
    isolated_database.execute("""UPDATE ai_report_worker_heartbeat
        SET seen_at = clock_timestamp() - INTERVAL '2 days' WHERE worker_id = 'w-old'""")
    assert repo.prune_worker_heartbeats(86400) == 1
    assert repo.active_workers(86400) == ["w-new"]
