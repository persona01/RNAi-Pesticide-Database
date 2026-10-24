"""Routing boundary tests; no business suites or real databases are run here."""
from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Load the router by file path so this test remains runnable from pytest even
# though the repository's ``scripts`` tree is not a Python package.
ROUTER_PATH = ROOT / "scripts" / "testing" / "test_router.py"
ROUTER_SPEC = importlib.util.spec_from_file_location("test_router_module", ROUTER_PATH)
assert ROUTER_SPEC is not None and ROUTER_SPEC.loader is not None
router = importlib.util.module_from_spec(ROUTER_SPEC)
sys.modules[ROUTER_SPEC.name] = router
ROUTER_SPEC.loader.exec_module(router)


@pytest.fixture
def sample(tmp_path):
    directory = tmp_path / "tests/backend"
    directory.mkdir(parents=True)
    (directory / "test_alpha.py").write_text("def test_alpha(): assert True\n", encoding="utf-8")
    (directory / "test_beta.py").write_text("def test_beta(): assert True\n", encoding="utf-8")
    return tmp_path


def test_directory_expansion_exclusion_and_overlapping_groups_execute_once(sample):
    groups = {
        "whole": router.TestGroup("whole", "Directory", ("tests/backend",)),
        "alpha": router.TestGroup("alpha", "Single", ("tests/backend/test_alpha.py",)),
        "exclude": router.TestGroup("exclude", "Filtered", ("tests/backend",), ("tests/backend/test_beta.py",)),
    }
    plan = router.build_plan(["whole", "alpha", "whole", "exclude"], groups, root=sample)
    assert plan.group_ids == ("whole", "alpha", "exclude")
    assert plan.paths == ("tests/backend/test_alpha.py", "tests/backend/test_beta.py")
    assert router.expand_group_paths(groups["exclude"], root=sample) == ("tests/backend/test_alpha.py",)


def test_bad_ids_and_empty_patterns_fail_before_execution(sample):
    for ids, groups in [([], {}), (["typo"], {}), (["missing"], {
        "missing": router.TestGroup("missing", "Missing", ("tests/backend/test_missing.py",))
    })]:
        with pytest.raises(router.GroupRoutingError):
            router.build_plan(ids, groups, root=sample)


def test_registry_rejects_malformed_fields_duplicate_ids_and_env_commands(tmp_path):
    config = tmp_path / "groups.json"
    for raw in (
        {"description": "Invalid excludes", "paths": ["tests/backend"], "exclude": "test_alpha.py"},
        {"description": "Invalid paths", "paths": ["../outside.py"]},
        {"description": "Shell override", "paths": ["tests/backend"], "command": "pytest"},
        {"description": "Env override", "paths": ["tests/backend"], "env": {"PYTHONPATH": "elsewhere"}},
    ):
        config.write_text(json.dumps({"schema_version": "test-group-routing-v1", "groups": {"bad": raw}}), encoding="utf-8")
        with pytest.raises(router.GroupRoutingError):
            router.load_registry(config)
    config.write_text('{"schema_version":"test-group-routing-v1","groups":{"same":{},"same":{}}}', encoding="utf-8")
    with pytest.raises(router.GroupRoutingError, match="duplicate"):
        router.load_registry(config)


def test_windows_absolute_and_escaping_paths_are_rejected(sample):
    for path in ("C:/private/test_secret.py", "C:test_secret.py", "tests/../test_secret.py",
                 "tests\\backend\\test_alpha.py", "/tmp/test_secret.py", "tests/backend/test_alpha.py::test_alpha"):
        with pytest.raises(router.GroupRoutingError):
            router.expand_group_paths(router.TestGroup("bad", "Bad", (path,)), root=sample)


def test_gate_environment_is_explicit_and_parent_environment_unchanged(sample):
    gate = "RUN_FACT_GRAPH_POSTGRES_TESTS"
    parent = {gate: "1", "PYTEST_ADDOPTS": "tests/backend",
              "POSTGRES_DSN": "retained-but-not-printed", "PATH": "inherited"}
    observed = []
    def runner(command, **kwargs):
        observed.append((command, kwargs))
        return SimpleNamespace(returncode=1)
    offline = router.TestPlan(("alpha",), ("tests/backend/test_alpha.py",), ())
    assert router.run_plan(offline, environ=parent, runner=runner, root=sample) == 1
    assert observed[0][1]["env"][gate] == "0"
    assert "PYTEST_ADDOPTS" not in observed[0][1]["env"]
    assert observed[0][1]["env"]["POSTGRES_DSN"] == parent["POSTGRES_DSN"]
    online = router.TestPlan(("postgres",), offline.paths, ((gate, "1"),))
    router.run_plan(online, environ=parent, runner=runner, root=sample)
    assert observed[1][1]["env"][gate] == "1"
    assert parent[gate] == "1" and parent["PYTEST_ADDOPTS"] == "tests/backend"
    assert observed[0][1]["cwd"] == sample and observed[0][1]["check"] is False


def test_conflicting_group_environment_fails(sample):
    groups = {str(i): router.TestGroup(str(i), "Gate", ("tests/backend/test_alpha.py",),
                                 env=(("RUN_FACT_GRAPH_POSTGRES_TESTS", str(i)),)) for i in (0, 1)}
    with pytest.raises(router.GroupRoutingError, match="conflicting"):
        router.build_plan(["0", "1"], groups, root=sample)


def test_pytest_options_cannot_add_unregistered_test_paths():
    plan = router.TestPlan(("alpha",), ("tests/backend/test_alpha.py",), ())
    for args in (["tests/backend"], ["-c", "other.ini"], ["--override-ini=testpaths=elsewhere"], ["-k"]):
        with pytest.raises(router.GroupRoutingError):
            router.pytest_command(plan, args)
    assert router.pytest_command(plan, ["-x", "-k", "alpha and not beta", "--durations=5"])[-4:] == [
        "-x", "-k", "alpha and not beta", "--durations=5"]


def test_actual_child_pytest_failure_exit_code_is_preserved(sample):
    (sample / "tests/backend/test_beta.py").write_text("def test_beta(): assert False\n", encoding="utf-8")
    groups = {"alpha": router.TestGroup("alpha", "Alpha", ("tests/backend/test_alpha.py",)),
              "beta": router.TestGroup("beta", "Beta", ("tests/backend/test_beta.py",))}
    def quiet_child(command, **kwargs):
        return subprocess.run(command, capture_output=True, **kwargs)
    assert router.run_plan(router.build_plan(["alpha"], groups, root=sample), root=sample, runner=quiet_child) == 0
    assert router.run_plan(router.build_plan(["beta"], groups, root=sample), root=sample, runner=quiet_child) == 1


def test_default_registry_covers_backend_without_aggregate_hiding_missing_modules():
    groups = router.load_registry()
    audit = router.audit_registry(groups)
    assert audit["valid"], audit["unassigned_files"]
    offline = router.build_plan(["backend_all"], groups)
    assert all(not path.endswith("_postgres.py") for path in offline.paths)
    for key, expected in (("fact_graph_postgres", "RUN_FACT_GRAPH_POSTGRES_TESTS"),
                          ("data_association_postgres", "RUN_FACT_GRAPH_POSTGRES_TESTS")):
        assert dict(router.build_plan([key], groups).env) == {expected: "1"}


def test_audit_finds_unregistered_files_despite_backend_all(sample):
    groups = {"backend_all": router.TestGroup("backend_all", "All", ("tests/backend",)),
              "alpha": router.TestGroup("alpha", "Alpha", ("tests/backend/test_alpha.py",))}
    audit = router.audit_registry(groups, root=sample)
    assert not audit["valid"] and audit["unassigned_files"] == ["tests/backend/test_beta.py"]


def test_json_request_dry_run_and_report_never_execute(tmp_path, monkeypatch, capsys):
    request = tmp_path / "request.json"
    request.write_text('{"group_ids":["data_association_core","data_association_core"]}', encoding="utf-8")
    report = tmp_path / "result.json"
    def forbidden(*args, **kwargs):
        pytest.fail("dry run must not invoke pytest")
    monkeypatch.setattr(router, "run_plan", forbidden)
    assert router.main(["--request", str(request), "--dry-run", "--json", "--report", str(report)]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["group_ids"] == ["data_association_core"] and len(plan["paths"]) == 1
    assert json.loads(report.read_text(encoding="utf-8"))["status"] == "planned"


def test_unknown_group_report_cannot_retain_prior_success(tmp_path, capsys):
    report = tmp_path / "result.json"
    report.write_text('{"status":"passed"}', encoding="utf-8")
    assert router.main(["--group-id", "does_not_exist", "--report", str(report)]) == 2
    assert "unknown test group" in capsys.readouterr().err
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "error" and data["exit_code"] == 2


def test_timeout_is_not_reported_as_success(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("pytest", 1)
    monkeypatch.setattr(router, "run_plan", timeout)
    report = tmp_path / "timeout.json"
    assert router.main(["--group-id", "smoke", "--timeout", "1", "--report", str(report)]) == 124
    assert json.loads(report.read_text(encoding="utf-8"))["status"] == "timeout"


def test_collection_and_filtered_success_cannot_pass_full_group_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(router, "run_plan", lambda *args, **kwargs: 0)
    report = tmp_path / "result.json"
    for options, expected in ((["--pytest-arg=--collect-only"], "collected"),
                              (["--pytest-arg=-k", "--pytest-arg=alpha"], "passed_subset"),
                              (["--pytest-arg=--lf"], "passed_subset")):
        assert router.main(["--group-id", "smoke", "--report", str(report), *options]) == 0
        assert json.loads(report.read_text(encoding="utf-8"))["status"] == expected


def test_cli_works_outside_repo_without_shell_glob_expansion(tmp_path):
    completed = subprocess.run([sys.executable, str(ROOT / "scripts/testing/test_router.py"),
                                "--group-id", "v16_core", "--dry-run", "--json"],
                               cwd=tmp_path, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["paths"] and all("*" not in path for path in result["paths"])
