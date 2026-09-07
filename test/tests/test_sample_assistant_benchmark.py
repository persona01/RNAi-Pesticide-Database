from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "paper_evaluation" / "sample_assistant_benchmark.py"
sys.path.insert(0, str(SCRIPT.parent))

from sample_assistant_benchmark import (  # noqa: E402
    QUOTAS,
    SamplingError,
    build_benchmark,
    load_candidates,
)


def _case(category: str, index: int, **updates: object) -> dict[str, object]:
    case: dict[str, object] = {
        "id": f"{category}-{index}",
        "question": f"Unique {category} question {index}?",
        "benchmark_category": category,
    }
    if category == "simple_multitask":
        case.update({"subtask_count": 2, "independent_subtasks": True})
    case.update(updates)
    return case


def _write_bank(directory: Path, extra: list[dict[str, object]] | None = None) -> None:
    cases = [
        _case(category, index)
        for category, quota in QUOTAS.items()
        for index in range(quota + 2)
    ]
    cases.extend(extra or [])
    (directory / "bank.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")


def test_build_benchmark_has_fixed_quotas_provenance_and_seed(tmp_path: Path) -> None:
    _write_bank(tmp_path)

    first = build_benchmark(tmp_path, seed=17, selection_policy="rules")
    second = build_benchmark(tmp_path, seed=17, selection_policy="rules")
    different = build_benchmark(tmp_path, seed=18, selection_policy="rules")

    assert first["case_count"] == 50
    assert first["quotas"] == QUOTAS
    assert first["sampling_seed"] == 17
    assert first["validation"]["valid"] is True
    assert first["cases"] == second["cases"]
    assert first["cases"] != different["cases"]
    assert all(case["source_file"] == "bank.json" for case in first["cases"])
    assert all(case["source_case_id"] for case in first["cases"])


def test_loader_deduplicates_and_logs_all_required_exclusions(tmp_path: Path) -> None:
    valid = _case("concept", 1)
    cases = [
        valid,
        _case("concept", 2, question=" UNIQUE concept question 1!!! "),
        _case("concept", 3, empty_result=True),
        _case("concept", 4, session_dependent=True),
        _case("concept", 5, multi_condition=True),
        _case("concept", 6, post_hoc=True),
    ]
    (tmp_path / "source.json").write_text(json.dumps(cases), encoding="utf-8")

    candidates, exclusions = load_candidates(tmp_path)

    assert [case["source_case_id"] for case in candidates] == ["concept-1"]
    assert {entry["reason"] for entry in exclusions} == {
        "duplicate_question",
        "empty_result",
        "session_dependency",
        "multiple_conditions",
        "post_hoc_rewrite",
    }


def test_simple_multitask_requires_exactly_two_independent_nonaggregate_tasks(tmp_path: Path) -> None:
    cases = [
        _case("simple_multitask", 1),
        _case("simple_multitask", 2, subtask_count=3),
        _case("simple_multitask", 3, independent_subtasks=False),
        _case("simple_multitask", 4, expected={"must_tools": ["top_values"]}),
        _case("simple_multitask", 5, assertions=["multi_filter_rows"]),
    ]
    (tmp_path / "source.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")

    candidates, exclusions = load_candidates(tmp_path)

    assert [case["source_case_id"] for case in candidates] == ["simple_multitask-1"]
    assert len([item for item in exclusions if item["reason"] == "ambiguous_or_ineligible_category"]) == 3
    assert any(item["reason"] == "multiple_conditions" for item in exclusions)


def test_shortage_fails_without_generating_questions(tmp_path: Path) -> None:
    _write_bank(tmp_path)
    data = json.loads((tmp_path / "bank.json").read_text(encoding="utf-8"))
    data["cases"] = [case for case in data["cases"] if case["benchmark_category"] != "out_of_scope"]
    (tmp_path / "bank.json").write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(SamplingError, match=r"out_of_scope: need 5, found 0"):
        build_benchmark(tmp_path, selection_policy="rules")


def test_cli_writes_valid_json(tmp_path: Path) -> None:
    bank = tmp_path / "bank"
    bank.mkdir()
    _write_bank(bank)
    output = tmp_path / "nested" / "benchmark.json"

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--input-dir",
            str(bank),
            "--output",
            str(output),
            "--seed",
            "9",
            "--selection-policy",
            "rules",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["case_count"] == 50
    assert payload["sampling_seed"] == 9
    assert payload["validation"]["valid"] is True


def test_repository_question_bank_can_fill_all_quotas() -> None:
    payload = build_benchmark(ROOT / "docs" / "query_test", seed=123)

    assert payload["case_count"] == 50
    assert payload["validation"]["quota_counts"] == QUOTAS
