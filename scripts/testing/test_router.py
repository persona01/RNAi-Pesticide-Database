"""Run registered backend test groups by stable group ID.

Examples:

    python scripts/testing/test_router.py --list
    python scripts/testing/test_router.py --group-id data_association_core
    python scripts/testing/test_router.py --group-id data_association_core --group-id data_association_postgres
    python scripts/testing/test_router.py --group-id fact_graph_core --dry-run

The router never evaluates a shell command string. It expands the repository's
JSON registry and invokes ``python -m pytest`` with an argument list.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import fnmatch
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import tempfile
import time
from typing import Callable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = ROOT / "tests" / "test_groups.json"
GROUP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
DATABASE_GATES = ("RUN_FACT_GRAPH_POSTGRES_TESTS", "RUN_WORKBENCH_POSTGRES_TESTS")


class GroupRoutingError(ValueError):
    """Raised when a test group registry or requested group is invalid."""


@dataclass(frozen=True)
class TestGroup:
    group_id: str
    description: str
    paths: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    env: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class TestPlan:
    group_ids: tuple[str, ...]
    paths: tuple[str, ...]
    env: tuple[tuple[str, str], ...]


def _as_string_tuple(value, *, field: str, group_id: str, allow_empty=False) -> tuple[str, ...]:
    if not isinstance(value, list) or (not value and not allow_empty) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise GroupRoutingError(f"group {group_id!r} requires a non-empty string list for {field}")
    return tuple(item.strip() for item in value)


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise GroupRoutingError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GroupRoutingError(f"cannot read valid JSON from {path}") from exc


def _validate_pattern(pattern: str) -> None:
    candidate = PureWindowsPath(pattern)
    if (candidate.drive or candidate.root or ".." in candidate.parts or
            "\\" in pattern or ":" in pattern or not pattern.startswith("tests/")):
        raise GroupRoutingError(f"test paths must stay under tests/ and use forward slashes: {pattern!r}")


def load_registry(path: Path = DEFAULT_REGISTRY) -> dict[str, TestGroup]:
    """Load and validate the versioned group registry."""
    payload = _read_json(path)
    if not isinstance(payload, dict) or payload.get("schema_version") != "test-group-routing-v1":
        raise GroupRoutingError("unsupported test group registry schema")
    if set(payload) - {"schema_version", "groups"}:
        raise GroupRoutingError("unknown registry fields")
    raw_groups = payload.get("groups")
    if not isinstance(raw_groups, dict) or not raw_groups:
        raise GroupRoutingError("test group registry must contain a non-empty groups object")

    groups: dict[str, TestGroup] = {}
    for group_id, raw in raw_groups.items():
        if not isinstance(group_id, str) or not GROUP_ID_RE.fullmatch(group_id):
            raise GroupRoutingError(f"invalid test group ID: {group_id!r}")
        if not isinstance(raw, dict):
            raise GroupRoutingError(f"group {group_id!r} must be an object")
        if set(raw) - {"description", "paths", "exclude", "env"}:
            raise GroupRoutingError(f"group {group_id!r} has unknown fields")
        description = raw.get("description")
        if not isinstance(description, str) or not description.strip():
            raise GroupRoutingError(f"group {group_id!r} requires a description")
        paths = _as_string_tuple(raw.get("paths"), field="paths", group_id=group_id)
        exclude = _as_string_tuple(raw.get("exclude", []), field="exclude", group_id=group_id, allow_empty=True)
        for pattern in (*paths, *exclude):
            _validate_pattern(pattern)
        raw_env = raw.get("env", {})
        if not isinstance(raw_env, dict):
            raise GroupRoutingError(f"group {group_id!r} env must be an object")
        env: list[tuple[str, str]] = []
        for key, value in raw_env.items():
            if key not in DATABASE_GATES or value not in ("0", "1"):
                raise GroupRoutingError(f"group {group_id!r} has an invalid environment entry")
            env.append((key, value))
        groups[group_id] = TestGroup(group_id, description.strip(), paths, exclude, tuple(sorted(env)))
    return groups


def _matches_exclude(relative_path: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatchcase(relative_path, pattern) or relative_path.startswith(pattern.rstrip("/") + "/")
               for pattern in patterns)


def expand_group_paths(group: TestGroup, *, root: Path = ROOT) -> tuple[str, ...]:
    """Expand registry paths into existing, repository-relative pytest paths."""
    resolved: list[str] = []
    root = root.resolve()
    for pattern in group.paths:
        _validate_pattern(pattern)
        matches = sorted(root.glob(pattern))
        if not matches:
            raise GroupRoutingError(f"group {group.group_id!r} path did not match: {pattern!r}")
        for match in matches:
            if not match.resolve().is_relative_to(root / "tests"):
                raise GroupRoutingError(f"group {group.group_id!r} path leaves tests/: {pattern!r}")
            files = sorted(match.rglob("test_*.py")) if match.is_dir() else [match]
            for file in files:
                if not file.resolve().is_relative_to(root / "tests"):
                    raise GroupRoutingError(f"group {group.group_id!r} contains a link outside tests/")
                relative = file.relative_to(root).as_posix()
                if _matches_exclude(relative, group.exclude):
                    continue
                if not file.is_file() or not file.name.startswith("test_") or file.suffix != ".py":
                    raise GroupRoutingError(f"group {group.group_id!r} selected a non-test file: {relative!r}")
                if relative not in resolved:
                    resolved.append(relative)
    if not resolved:
        raise GroupRoutingError(f"group {group.group_id!r} resolved to no test paths")
    return tuple(resolved)


def build_plan(group_ids: Sequence[str], groups: Mapping[str, TestGroup], *, root: Path = ROOT) -> TestPlan:
    """Resolve IDs, paths and environment in CLI order, rejecting conflicts."""
    if not group_ids:
        raise GroupRoutingError("at least one --group-id is required")
    ordered_ids: list[str] = []
    paths: list[str] = []
    env: dict[str, str] = {}
    for group_id in group_ids:
        if group_id not in groups:
            available = ", ".join(sorted(groups))
            raise GroupRoutingError(f"unknown test group {group_id!r}; available: {available}")
        if group_id not in ordered_ids:
            ordered_ids.append(group_id)
        group = groups[group_id]
        for path in expand_group_paths(group, root=root):
            if path not in paths:
                paths.append(path)
        for key, value in group.env:
            previous = env.get(key)
            if previous is not None and previous != value:
                raise GroupRoutingError(f"test groups set conflicting values for {key}")
            env[key] = value
    return TestPlan(tuple(ordered_ids), tuple(paths), tuple(sorted(env.items())))


def pytest_command(plan: TestPlan, pytest_args: Sequence[str] = ()) -> list[str]:
    _validate_pytest_args(pytest_args)
    return [sys.executable, "-m", "pytest", "-q", *plan.paths, *pytest_args]


def _validate_pytest_args(args: Sequence[str]) -> None:
    # Positional paths, -c, --override-ini and plugins could silently broaden an
    # ID's scope. Support only reporting and narrowing options at this boundary.
    flags = {"-q", "-v", "-vv", "-x", "--collect-only", "--lf", "--ff", "--disable-warnings"}
    expects_value = False
    for arg in args:
        if expects_value:
            if not arg or arg.startswith("-"):
                raise GroupRoutingError("-k requires a nonempty selection expression")
            expects_value = False
        elif arg == "-k":
            expects_value = True
        elif arg in flags or re.fullmatch(r"--(?:maxfail|durations)=\d+", arg) or re.fullmatch(r"--tb=(?:auto|long|short|line|native|no)", arg):
            continue
        else:
            raise GroupRoutingError(f"unsupported pytest argument: {arg!r}")
    if expects_value:
        raise GroupRoutingError("-k requires a selection expression")


def _display_plan(plan: TestPlan, command: Sequence[str]) -> None:
    print(f"groups: {', '.join(plan.group_ids)}")
    print(f"paths ({len(plan.paths)}):")
    for path in plan.paths:
        print(f"  {path}")
    if plan.env:
        print("environment:")
        for key, value in plan.env:
            print(f"  {key}={value}")
    print("command:")
    print("  " + subprocess.list2cmdline(command))
    sys.stdout.flush()


def run_plan(
    plan: TestPlan,
    *,
    pytest_args: Sequence[str] = (),
    environ: Mapping[str, str] | None = None,
    runner: Callable[..., object] | None = None,
    root: Path = ROOT,
    timeout: float | None = None,
) -> int:
    env = dict(environ if environ is not None else os.environ)
    # A leftover opt-in or PYTEST_ADDOPTS must not expand the submitted ID.
    env.update(dict.fromkeys(DATABASE_GATES, "0"))
    env.pop("PYTEST_ADDOPTS", None)
    env.update(dict(plan.env))
    completed = (runner or subprocess.run)(pytest_command(plan, pytest_args), cwd=root, env=env, check=False, timeout=timeout)
    return int(getattr(completed, "returncode", completed))


def audit_registry(groups: Mapping[str, TestGroup], *, root: Path = ROOT) -> dict:
    mapping = {group_id: list(expand_group_paths(group, root=root)) for group_id, group in groups.items()}
    owned = {path for group_id, paths in mapping.items() if group_id not in {"backend_all", "smoke"} for path in paths}
    tests = {path.relative_to(root).as_posix() for path in (root / "tests/backend").rglob("test_*.py")}
    missing = sorted(tests - owned)
    return {"valid": not missing, "group_count": len(groups), "backend_file_count": len(tests),
            "unassigned_files": missing, "groups": mapping}


def _write_report(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group-id", action="append", help="Registered test group ID; repeat to compose groups")
    parser.add_argument("--config", type=Path, default=DEFAULT_REGISTRY, help="Group registry JSON path")
    parser.add_argument("--list", action="store_true", help="List registered groups and exit")
    parser.add_argument("--check-registry", action="store_true", help="Validate all paths and find backend tests without a module ID")
    parser.add_argument("--dry-run", action="store_true", help="Print the resolved plan without running pytest")
    parser.add_argument("--json", action="store_true", help="JSON output for list, check-registry or dry-run")
    parser.add_argument("--request", type=Path, help='Deployment request JSON: {"group_ids": ["data_association_core"]}')
    parser.add_argument("--report", type=Path, help="Write resolved plan, duration and exit code as JSON")
    parser.add_argument("--timeout", type=float, help="Maximum pytest runtime in seconds")
    parser.add_argument("--pytest-arg", action="append", default=[], help="Extra pytest argument; repeat as needed")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    started = time.monotonic()
    report = {"schema_version": "test-route-result-v1", "status": "error", "exit_code": 2}
    code = 2
    try:
        if sum((args.list, args.check_registry, args.dry_run)) > 1:
            raise GroupRoutingError("choose only one of --list, --check-registry or --dry-run")
        if args.json and not (args.list or args.check_registry or args.dry_run):
            raise GroupRoutingError("--json requires --list, --check-registry or --dry-run; use --report for execution")
        if args.timeout is not None and (not 0 < args.timeout < float("inf")):
            raise GroupRoutingError("--timeout must be a finite positive number")
        groups = load_registry(args.config)
        if args.list:
            items = {key: asdict(groups[key]) for key in sorted(groups)}
            if args.json:
                print(json.dumps(items, ensure_ascii=False))
            else:
                for key, item in items.items():
                    print(f"{key}\t{item['description']}")
            report.update(status="listed", groups=items)
            code = 0
        elif args.check_registry:
            audit = audit_registry(groups)
            if args.json:
                print(json.dumps(audit, ensure_ascii=False, indent=2))
            else:
                print(f"Registry: {audit['group_count']} groups, {audit['backend_file_count']} backend files, "
                      f"{len(audit['unassigned_files'])} unassigned")
                for path in audit["unassigned_files"]:
                    print(f"  UNASSIGNED: {path}")
            report.update(status="validated" if audit["valid"] else "error", **audit)
            code = 0 if audit["valid"] else 2
        else:
            ids = args.group_id or []
            if args.request:
                submitted = _read_json(args.request)
                if not isinstance(submitted, dict) or set(submitted) != {"group_ids"}:
                    raise GroupRoutingError("request must contain only group_ids")
                ids += list(_as_string_tuple(submitted["group_ids"], field="group_ids", group_id="request"))
            plan = build_plan(ids, groups)
            command = pytest_command(plan, args.pytest_arg)
            report.update(asdict(plan), command=command)
            if args.json:
                print(json.dumps(asdict(plan), ensure_ascii=False, indent=2))
            else:
                _display_plan(plan, command)
            if args.dry_run:
                report["status"], code = "planned", 0
            else:
                code = run_plan(plan, pytest_args=args.pytest_arg, timeout=args.timeout)
                report["status"] = "passed" if code == 0 else "failed"
                if code == 0 and "--collect-only" in args.pytest_arg:
                    report["status"] = "collected"
                elif code == 0 and any(arg in args.pytest_arg for arg in ("-k", "--lf")):
                    report["status"] = "passed_subset"
    except (GroupRoutingError, OSError) as exc:
        report["error"] = str(exc)
        print(f"test-router: {exc}", file=sys.stderr)
    except subprocess.TimeoutExpired:
        report["status"], code = "timeout", 124
    except KeyboardInterrupt:
        report["status"], code = "interrupted", 130
    report.update(exit_code=code, duration_seconds=round(time.monotonic() - started, 3))
    if args.report:
        try:
            _write_report(args.report, report)
        except OSError as exc:
            print(f"test-router: cannot write report: {exc}", file=sys.stderr)
            return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
