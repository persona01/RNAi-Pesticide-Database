"""Offline contract/transaction checks; PostgreSQL semantics live in the opt-in group."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from backend_operator.ai_workbench_repository import (
    RepositoryConflict, WorkbenchRepository, ensure_ai_workbench_schema,
)

OWNER = "private-session-a"
WID, RID = str(uuid4()), str(uuid4())
STAMP = datetime(2026, 9, 14, tzinfo=timezone.utc)


def bound_snapshot(**changes):
    return dict(revision=3, workspace_id=WID, report_id=RID) | changes


def workspace_row(**changes):
    return dict(id=UUID(WID), owner_session_id=OWNER, title="Saved", revision=3,
                state_json={"materials": []}, created_at=STAMP, updated_at=STAMP, **changes)


def report_row(status="pending", **changes):
    row = dict(id=UUID(RID), workspace_id=UUID(WID), status=status,
               input_snapshot_json=bound_snapshot(), result_json=None, error_json=None,
               created_at=STAMP, started_at=None, deadline_at=None, finished_at=None)
    row.update(changes)
    return row


class ScriptedConnection:
    """Supply DB outcomes without pretending to implement PostgreSQL semantics."""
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


def repository(*responses):
    conn = ScriptedConnection(*responses)
    factory = Mock(return_value=conn)
    return WorkbenchRepository(conn_factory=factory), conn, factory


def assert_closed(conn, *, committed=True):
    assert not conn.responses
    conn.close.assert_called_once_with()
    if committed:
        conn.commit.assert_called_once_with()
        conn.rollback.assert_not_called()
    else:
        conn.rollback.assert_called_once_with()
        conn.commit.assert_not_called()
    assert all(not sql.startswith(("CREATE", "ALTER", "DROP")) for sql, _ in conn.calls)


def test_constructor_is_lazy_and_default_factory_uses_existing_database(monkeypatch):
    conn = ScriptedConnection(workspace_row())
    factory = Mock(return_value=conn)
    monkeypatch.setitem(sys.modules, "database", SimpleNamespace(get_db=factory))
    repo = WorkbenchRepository()
    factory.assert_not_called()
    assert repo.get_workspace(OWNER, WID)["id"] == WID
    factory.assert_called_once_with()
    assert_closed(conn)


def test_create_serializes_bound_json_and_parameters_without_owner_disclosure():
    saved = workspace_row()
    saved["state_json"] = '{"materials":[{"text":"RNA\\n中文"}]}'
    repo, conn, _ = repository(saved)
    state = {"materials": [{"text": "RNA\n中文"}]}
    result = repo.create_workspace(OWNER, "title '; --", state)
    assert result["state"] == state
    assert result["created_at"] == STAMP.isoformat()
    assert result["id"] == WID
    assert "owner_session_id" not in result and "state_json" not in result
    sql, params = conn.calls[0]
    assert "title '; --" not in sql
    assert UUID(params[0]).version == 4
    assert params[1:3] == (OWNER, "title '; --")
    assert json.loads(params[3]) == state
    assert saved["state_json"].startswith("{")  # input row was not mutated
    assert_closed(conn)


@pytest.mark.parametrize("action", [
    lambda r: r.get_workspace("other", WID),
    lambda r: r.update_workspace("other", WID, -1, "bad", object()),
    lambda r: r.create_report("other", WID, -1, object()),
    lambda r: r.get_report("other", WID, RID),
    lambda r: r.list_reports("other", WID),
    lambda r: r.start_report("other", WID, RID),
    lambda r: r.finish_report("other", WID, RID, "completed"),
])
def test_inaccessible_workspace_returns_none_before_validation_or_mutation(action):
    repo, conn, _ = repository(None)
    assert action(repo) is None
    assert len(conn.calls) == 1
    assert "owner_session_id = %s" in conn.calls[0][0]
    assert conn.calls[0][1] == ("other", WID)
    assert_closed(conn)


@pytest.mark.parametrize("method,args", [
    ("get_workspace", ("bad-id",)),
    ("update_workspace", ("bad-id", 1, "title", {})),
    ("create_report", ("bad-id", 1, {})),
    ("get_report", (WID, "bad-id")),
    ("list_reports", ("bad-id",)),
    ("start_report", ("bad-id", RID)),
    ("finish_report", (WID, "bad-id", "completed")),
])
def test_invalid_ids_are_inaccessible_without_opening_connection(method, args):
    repo, _, factory = repository()
    assert getattr(repo, method)(OWNER, *args) is None
    factory.assert_not_called()


@pytest.mark.parametrize("expected", [2, "3", True, None])
def test_stale_or_invalid_revision_cannot_write(expected):
    repo, conn, _ = repository(workspace_row())
    with pytest.raises(RepositoryConflict):
        repo.update_workspace(OWNER, WID, expected, "changed", {})
    assert len(conn.calls) == 1
    assert conn.calls[0][0].endswith("FOR UPDATE")
    assert_closed(conn, committed=False)


def test_snapshot_rechecks_locked_revision_and_keeps_bound_input():
    snapshot = bound_snapshot(question="RNA", materials=[{"id": "m1"}])
    repo, conn, _ = repository(workspace_row(), report_row(input_snapshot_json=snapshot))
    assert repo.create_report(OWNER, WID, 3, snapshot)["input_snapshot"] == snapshot
    assert conn.calls[0][0].endswith("FOR UPDATE")
    sql, params = conn.calls[1]
    assert "w.owner_session_id = %s AND w.id = %s AND w.revision = %s" in sql
    assert params[2:] == (OWNER, WID, 3)
    assert params[0] == RID
    assert json.loads(params[1]) == snapshot
    assert_closed(conn)


@pytest.mark.parametrize("expected,snapshot", [
    (2, bound_snapshot(revision=2)), (3, bound_snapshot(revision=2)),
    (3, {}), (3, bound_snapshot(revision="3")), (True, bound_snapshot(revision=True)),
    (3, {"workspace_revision": 3, "workspace_id": WID, "report_id": RID}),
])
def test_snapshot_race_or_mismatched_version_never_inserts(expected, snapshot):
    repo, conn, _ = repository(workspace_row())
    with pytest.raises(RepositoryConflict):
        repo.create_report(OWNER, WID, expected, snapshot)
    assert len(conn.calls) == 1
    assert_closed(conn, committed=False)


@pytest.mark.parametrize("changes", [
    {"workspace_id": str(uuid4())}, {"workspace_id": None},
    {"report_id": "invalid"}, {"report_id": None},
])
def test_snapshot_identity_mismatch_never_inserts(changes):
    repo, conn, _ = repository(workspace_row())
    with pytest.raises(ValueError, match="identify its report and workspace"):
        repo.create_report(OWNER, WID, 3, bound_snapshot(**changes))
    assert len(conn.calls) == 1
    assert_closed(conn, committed=False)


def test_insert_error_rolls_back_and_releases_connection():
    repo, conn, _ = repository(workspace_row(), RuntimeError("storage failure"))
    with pytest.raises(RuntimeError, match="storage failure"):
        repo.create_report(OWNER, WID, 3, bound_snapshot())
    assert_closed(conn, committed=False)


def test_pending_start_is_conditional_and_uses_database_time():
    repo, conn, _ = repository(workspace_row(), None, report_row(), None, report_row("running"))
    assert repo.start_report(OWNER, WID, RID, 60)["status"] == "running"
    query, params = conn.calls[-1]
    assert "r.status = 'pending'" in query
    assert "statement_timestamp()" in query
    assert params == (60, OWNER, WID, RID)
    assert all("owner_session_id = %s" in sql for sql, _ in conn.calls)
    assert_closed(conn)


@pytest.mark.parametrize("status", ["running", "completed", "failed", "cancelled", "interrupted"])
def test_repeat_start_conflicts_and_commits_any_expiration(status):
    repo, conn, _ = repository(workspace_row(), None, report_row(status))
    with pytest.raises(RepositoryConflict):
        repo.start_report(OWNER, WID, RID)
    assert_closed(conn)


def test_other_running_report_conflicts():
    repo, conn, _ = repository(workspace_row(), None, report_row(), {"id": uuid4()})
    with pytest.raises(RepositoryConflict, match="already running"):
        repo.start_report(OWNER, WID, RID)
    assert_closed(conn)


@pytest.mark.parametrize("terminal", ["completed", "failed", "cancelled", "interrupted"])
def test_late_completion_cannot_overwrite_terminal(terminal):
    repo, conn, _ = repository(workspace_row(), None, report_row(terminal))
    with pytest.raises(RepositoryConflict):
        repo.finish_report(OWNER, WID, RID, "completed", result={"late": True})
    assert not any("result_json =" in sql for sql, _ in conn.calls)
    assert_closed(conn)


def test_deadline_crossing_during_completion_recovers_and_commits_interruption():
    repo, conn, _ = repository(workspace_row(), None, report_row("running"), None, None)
    with pytest.raises(RepositoryConflict):
        repo.finish_report(OWNER, WID, RID, "completed", result={"status": "insufficient_evidence"})
    query, _ = conn.calls[-2]
    assert "r.status = 'running' AND r.deadline_at > clock_timestamp()" in query
    assert "'interrupted'" in conn.calls[-1][0]
    assert_closed(conn)


def test_get_report_reads_without_locking_or_writing():
    repo, conn, _ = repository(workspace_row(), report_row(
        "completed", result_json='{"status":"insufficient_evidence"}',
        error_json=None, finished_at=STAMP))
    result = repo.get_report(OWNER, WID, RID)
    assert result["report"] == {"status": "insufficient_evidence"}
    assert result["error"] is None and result["finished_at"] == STAMP.isoformat()
    assert result["workspace_id"] == WID
    # Status polling must not take the workspace row lock or write on the read path.
    assert "FOR UPDATE" not in conn.calls[0][0]
    assert all("UPDATE ai_analysis_reports" not in sql for sql, _ in conn.calls)
    assert_closed(conn)


def test_get_report_expires_an_overdue_run_before_returning_it():
    past = datetime(2026, 9, 1, tzinfo=timezone.utc)
    repo, conn, _ = repository(
        workspace_row(),
        report_row("running", started_at=past, deadline_at=past),
        None,
        report_row("interrupted", started_at=past, deadline_at=past, finished_at=STAMP,
                   error_json={"code": "deadline_exceeded"}),
    )
    result = repo.get_report(OWNER, WID, RID)
    assert result["status"] == "interrupted"
    assert result["error"]["code"] == "deadline_exceeded"
    query, params = conn.calls[2]
    assert "r.status = 'running' AND r.deadline_at <= clock_timestamp()" in query
    assert params == (OWNER, WID, RID)
    assert_closed(conn)


def test_list_workspaces_paginates_with_owner_and_stable_order():
    repo, conn, _ = repository([])
    assert repo.list_workspaces(OWNER, limit=2, offset=4) == []
    query, params = conn.calls[0]
    assert "ORDER BY updated_at DESC, id DESC LIMIT %s OFFSET %s" in query
    assert params == (OWNER, 2, 4)
    assert "state_json" not in query
    assert_closed(conn)


@pytest.mark.parametrize("seconds", [0, -1, 601, True, 1.5])
def test_deadline_is_bounded(seconds):
    repo, _, factory = repository()
    with pytest.raises(ValueError):
        repo.start_report(OWNER, WID, RID, seconds)
    factory.assert_not_called()


def test_schema_is_explicit_idempotent_ddl_and_does_not_commit():
    conn = ScriptedConnection(*([None] * 32))
    ensure_ai_workbench_schema(conn)
    ensure_ai_workbench_schema(conn)
    half = len(conn.calls) // 2
    assert conn.calls[:half] == conn.calls[half:]
    assert all("IF NOT EXISTS" in query for query, _ in conn.calls)
    first_run = [query for query, _ in conn.calls[:half]]
    assert sum("CREATE TABLE" in query for query in first_run) == 4
    assert any("WHERE status = 'running'" in query for query in first_run)
    conn.commit.assert_not_called()
    conn.close.assert_not_called()


def test_schema_adds_revision_to_a_workspace_table_created_before_it_existed():
    """A hand-written legacy table must converge without a manual ALTER."""
    conn = ScriptedConnection(*([None] * 16))
    ensure_ai_workbench_schema(conn)
    statements = [query for query, _ in conn.calls]
    repair = [query for query in statements
              if query.startswith("ALTER TABLE ai_workspaces")]
    assert repair == ["ALTER TABLE ai_workspaces ADD COLUMN IF NOT EXISTS revision "
                      "BIGINT NOT NULL DEFAULT 1 CHECK (revision >= 1)"]
    assert statements.index(repair[0]) == 1, "repair runs right after the create"


def test_unique_running_index_violation_is_a_repository_conflict():
    error = RuntimeError("duplicate running report")
    error.sqlstate = "23505"
    error.diag = SimpleNamespace(constraint_name="ai_analysis_reports_one_running")
    repo, conn, _ = repository(workspace_row(), None, report_row(), None, error)
    with pytest.raises(RepositoryConflict):
        repo.start_report(OWNER, WID, RID)
    assert_closed(conn, committed=False)


@pytest.fixture
def paper_service():
    from services.workbench.service import WorkbenchService

    submission = {"id": 9, "status": "done", "finished_at": STAMP,
                  "updated_at": STAMP, "sha256": "paper-sha"}
    # Match get_entities_for_requester: stage is not a returned field.
    entities = {"submission_id": 9, "status": "done", "sha256": "paper-sha",
                "result_version": str(STAMP), "rows": [], "offset": 0,
                "limit": 200, "has_more": False}
    material = {"id": "paper", "kind": "paper", "source": {"submission_id": 9}}
    repo = Mock()
    repo.get_workspace.return_value = {"revision": 3, "state": {
        "materials": [material], "requests": []}}
    repo.create_report.side_effect = lambda owner, wid, revision, snapshot: {
        "id": snapshot["report_id"], "input_snapshot": snapshot}
    service = WorkbenchService(repo, reader_lookup=Mock(return_value=submission),
                               reader_entities=Mock(return_value=entities))
    return SimpleNamespace(service=service, repo=repo, submission=submission,
                           entities=entities, material=material)


@pytest.mark.parametrize("table", ["sigs", "higs", "migs", "vigs", "others"])
def test_case_lookup_binds_text_row_id_after_integer_validation(monkeypatch, table):
    from services.workbench.service import WorkbenchService

    row = {"row_id": "3458"}
    conn = ScriptedConnection(row)
    factory = Mock(return_value=conn)
    monkeypatch.setitem(sys.modules, "database", SimpleNamespace(get_db=factory))
    result = WorkbenchService().case_lookup({"table": table, "row_id": 3458})
    assert conn.calls == [(f'SELECT * FROM "{table}" WHERE row_id = %s', ("3458",))]
    assert result["row_id"] == 3458
    assert result["record"] == row
    conn.close.assert_called_once_with()


@pytest.mark.parametrize("row_id", [0, -1, True, 3458.0, None])
def test_case_lookup_rejects_nonpositive_or_noninteger_ids_before_connection(monkeypatch, row_id):
    from services.workbench.materials import WorkbenchError
    from services.workbench.service import WorkbenchService

    factory = Mock(side_effect=AssertionError("Invalid input must not open a connection"))
    monkeypatch.setitem(sys.modules, "database", SimpleNamespace(get_db=factory))
    with pytest.raises(WorkbenchError, match="Invalid public database case reference"):
        WorkbenchService().case_lookup({"table": "others", "row_id": row_id})
    factory.assert_not_called()


def test_case_lookup_normalizes_numeric_string_id(monkeypatch):
    from services.workbench.service import WorkbenchService

    conn = ScriptedConnection({"row_id": "3458"})
    factory = Mock(return_value=conn)
    monkeypatch.setitem(sys.modules, "database", SimpleNamespace(get_db=factory))
    result = WorkbenchService().case_lookup({"table": "others", "row_id": " 3458 "})
    assert result["row_id"] == 3458
    assert conn.calls == [('SELECT * FROM "others" WHERE row_id = %s', ("3458",))]
    conn.close.assert_called_once_with()


@pytest.mark.parametrize("submission_status", ["done", "completed"])
@pytest.mark.parametrize("entity_status", ["done", "completed"])
def test_reader_completion_aliases_freeze_snapshot_without_stage(
        paper_service, submission_status, entity_status):
    from services.workbench.materials import MaterialInput, normalize_material

    h = paper_service
    h.submission["status"] = submission_status
    h.entities["status"] = entity_status
    material = normalize_material(MaterialInput(**h.material), OWNER,
                                  h.service.reader_lookup, h.service.case_lookup)
    assert material["normalized"]["status"] == "completed"
    report = h.service.create_report(OWNER, WID, 3, ["paper"], [], "Analyze")
    frozen = report["input_snapshot"]["materials"][0]["normalized"]
    assert frozen["result_version"] == str(STAMP)
    assert frozen["reader_entities"] == h.entities
    assert h.submission["status"] == submission_status


@pytest.mark.parametrize("status", ["pending", "processing", "failed", "cancelled"])
@pytest.mark.parametrize("boundary", ["submission", "entities"])
def test_unfinished_reader_cannot_freeze_snapshot(paper_service, status, boundary):
    from services.workbench.materials import WorkbenchError

    h = paper_service
    h.submission["status"] = "completed"
    getattr(h, boundary)["status"] = status
    with pytest.raises(WorkbenchError) as caught:
        h.service.create_report(OWNER, WID, 3, ["paper"], [], "Analyze")
    assert caught.value.code == ("MATERIALS_NOT_READY" if boundary == "submission" else "MATERIAL_CHANGED")
    h.repo.create_report.assert_not_called()


@pytest.mark.parametrize("status", ["done", "completed"])
def test_completed_reader_version_change_still_rejects_snapshot(paper_service, status):
    from services.workbench.materials import WorkbenchError

    h = paper_service
    h.submission["status"] = h.entities["status"] = status
    h.entities["result_version"] = "newer-extraction"
    with pytest.raises(WorkbenchError) as caught:
        h.service.create_report(OWNER, WID, 3, ["paper"], [], "Analyze")
    assert caught.value.code == "MATERIAL_CHANGED"
    h.repo.create_report.assert_not_called()


def test_next_report_receives_only_server_resolved_prior_finding_context(paper_service):
    from test_workbench_report_reference import completed_report

    h = paper_service
    source = completed_report()
    source["report"]["workspace_id"] = WID
    source["report"]["report_id"] = "prior-report"
    h.repo.get_report.return_value = {"id": "prior-report", "status": "completed",
                                      "report": {"report": source["report"]}}
    created = h.service.create_report(OWNER, WID, 3, ["paper"], [], "Compare again",
                                      source_report_id="prior-report", source_finding_ids=["finding-1"])
    frozen = created["input_snapshot"]
    assert frozen["question"] == "Compare again"
    assert frozen["prior_report_context"]["findings"][0]["id"] == "finding-1"
    assert frozen["prior_report_context"]["evidence"][0]["evidence_unit_id"] == "unit-1"
    assert frozen["prior_report_context"]["report_id"] == "prior-report"
    h.repo.get_report.assert_called_once_with(OWNER, WID, "prior-report")
