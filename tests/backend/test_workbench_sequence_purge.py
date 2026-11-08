from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/maintenance/purge_workbench_sequence_materials.py"


def load_script():
    spec = importlib.util.spec_from_file_location("purge_workbench_sequence_materials", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


purge_script = load_script()


def state_with(*materials, requests=(), selection=None):
    return {
        "schema_version": "ai-workspace/1",
        "materials": list(materials),
        "requests": list(requests),
        "selection": selection or {"material_ids": [], "request_ids": []},
    }


def test_removes_sequence_material_with_its_requests_and_selection_refs():
    state = state_with(
        {"id": "keep", "kind": "text", "source": {"raw_text": "x"}},
        {"id": "gone", "kind": "sequence", "source": {"raw_text": "ACGT"}},
        requests=[{"id": "q-keep", "material_id": "keep", "text": "a"},
                  {"id": "q-gone", "material_id": "gone", "text": "b"}],
        selection={"material_ids": ["keep", "gone"], "request_ids": ["q-keep", "q-gone"]},
    )
    cleaned, removed = purge_script.clean_state(state)
    assert removed == ["gone"]
    assert [m["id"] for m in cleaned["materials"]] == ["keep"]
    assert [r["id"] for r in cleaned["requests"]] == ["q-keep"]
    assert cleaned["selection"] == {"material_ids": ["keep"], "request_ids": ["q-keep"]}
    # The input state is not mutated: a dry run must not change the caller's data.
    assert [m["id"] for m in state["materials"]] == ["keep", "gone"]


def test_leaves_state_without_sequence_materials_untouched():
    state = state_with({"id": "keep", "kind": "table", "source": {"columns": [], "rows": []}})
    cleaned, removed = purge_script.clean_state(state)
    assert removed == []
    assert cleaned is state


@pytest.mark.parametrize("value", [None, {}, {"materials": "bad"}, {"materials": [{"kind": "sequence"}]}])
def test_tolerates_malformed_state(value):
    cleaned, removed = purge_script.clean_state(value)
    assert removed == []


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class FakeConnection:
    def __init__(self, workspaces=(), reports=()):
        self.workspaces = list(workspaces)
        self.reports = list(reports)
        self.calls = []
        self.committed = False
        self.rolled_back = False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if "FROM ai_workspaces" in sql:
            return FakeCursor(self.workspaces)
        if "FROM ai_analysis_reports" in sql:
            return FakeCursor(self.reports)
        return FakeCursor([])

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def workspace_row(state, *, revision=3):
    return {"id": "w1", "revision": revision, "state_json": json.dumps(state)}


def test_dry_run_reports_without_writing():
    conn = FakeConnection(workspaces=[workspace_row(state_with({"id": "gone", "kind": "sequence"}))])
    summary = purge_script.purge(conn)
    assert summary == {"workspaces": [{"id": "w1", "removed": ["gone"]}], "reports": [], "applied": False}
    assert not any(sql.startswith("UPDATE") for sql, _ in conn.calls)


def test_apply_updates_the_workspace_and_bumps_revision():
    state = state_with({"id": "gone", "kind": "sequence"},
                       requests=[{"id": "q1", "material_id": "gone", "text": "x"}],
                       selection={"material_ids": ["gone"], "request_ids": ["q1"]})
    conn = FakeConnection(workspaces=[workspace_row(state, revision=7)])
    summary = purge_script.purge(conn, apply=True)
    assert summary["applied"] is True
    updates = [(sql, params) for sql, params in conn.calls if sql.lstrip().startswith("UPDATE")]
    assert len(updates) == 1
    sql, params = updates[0]
    assert "revision = revision + 1" in sql
    assert params[1:] == ("w1", 7)
    written = json.loads(params[0])
    assert written["materials"] == []
    assert written["requests"] == []
    assert written["selection"] == {"material_ids": [], "request_ids": []}


def test_report_snapshots_are_only_rewritten_when_explicitly_requested():
    snapshot = state_with({"id": "gone", "kind": "sequence"})
    dry = FakeConnection(reports=[{"id": "r1", "input_snapshot_json": json.dumps(snapshot)}])
    summary = purge_script.purge(dry)
    assert summary["reports"] == [{"id": "r1", "removed": ["gone"]}]
    assert not any(sql.startswith("UPDATE") for sql, _ in dry.calls)

    applied = FakeConnection(reports=[{"id": "r1", "input_snapshot_json": json.dumps(snapshot)}])
    purge_script.purge(applied, apply=True)
    assert not any(sql.startswith("UPDATE") for sql, _ in applied.calls)

    rewritten = FakeConnection(reports=[{"id": "r1", "input_snapshot_json": json.dumps(snapshot)}])
    purge_script.purge(rewritten, apply=True, include_reports=True)
    updates = [(sql, params) for sql, params in rewritten.calls if sql.lstrip().startswith("UPDATE")]
    assert len(updates) == 1
    assert json.loads(updates[0][1][0])["materials"] == []


def test_main_commits_after_apply_and_closes_the_connection():
    conn = FakeConnection(workspaces=[workspace_row(state_with({"id": "gone", "kind": "sequence"}))])
    exit_code = purge_script.main(["--apply"], connect=lambda: conn)
    assert exit_code == 0
    assert conn.committed is True


def test_main_reports_an_unreachable_database_without_traceback(capsys):
    def broken_connect():
        raise RuntimeError("pool exhausted")

    exit_code = purge_script.main([], connect=broken_connect)
    assert exit_code == 2
    assert "Cannot open a database connection" in capsys.readouterr().err


def test_main_rolls_back_on_failure():
    class Broken(FakeConnection):
        def execute(self, sql, params=()):
            raise RuntimeError("db down")

    conn = Broken()
    with pytest.raises(RuntimeError):
        purge_script.main(["--apply"], connect=lambda: conn)
    assert conn.rolled_back is True
