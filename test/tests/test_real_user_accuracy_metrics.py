from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "tools" / "paper_evaluation" / "real_user_accuracy_metrics.py"
SPEC = importlib.util.spec_from_file_location("real_user_accuracy_metrics", PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def _case(case_id: str, category: str, v16: float, no_tool: float) -> dict:
    return {
        "case_id": case_id,
        "category": category,
        "question_scope": {},
        "systems": {
            "v16": {"score": v16},
            "no_tool": {"score": no_tool},
        },
    }


def test_aggregate_reports_uniform_score_thresholds_and_partial_credit() -> None:
    reviews = [_case("a", "concept", 1, 0.5), _case("b", "concept", 0.75, 0)]
    metrics = MODULE.aggregate(reviews, expected_count=2)
    v16 = metrics["systems"]["v16"]["overall"]
    assert v16["mean_score"] == pytest.approx(0.875)
    assert v16["usable_success_count"] == 2
    assert v16["usable_success_rate"] == 1
    assert v16["strict_success_count"] == 2
    assert v16["strict_success_rate"] == 1
    assert v16["fully_correct_count"] == 1
    assert v16["fully_correct_rate"] == 0.5
    no_tool = metrics["systems"]["no_tool"]["overall"]
    assert no_tool["partially_useful"] == 1
    assert no_tool["unusable"] == 1


def test_load_reviews_discards_legacy_ambiguous_success(tmp_path: Path) -> None:
    payload = {"reviewed_cases": [_case("a", "concept", 0.5, 0)]}
    payload["reviewed_cases"][0]["systems"]["v16"]["success"] = True
    path = tmp_path / "review.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    review = MODULE.load_reviews([path])[0]
    assert review["systems"]["v16"] == {"score": 0.5}


def test_load_reviews_adds_existing_output_provenance(tmp_path: Path) -> None:
    path = tmp_path / "review.json"
    path.write_text(json.dumps({"reviewed_cases": [_case("a", "concept", 1, 0)]}), encoding="utf-8")
    review = MODULE.load_reviews([path])[0]
    assert review["source_files"] == [
        "review_packets_final/cases/a/gold_final.json",
        "review_packets_final/cases/a/system_outputs.json",
    ]


def test_validate_against_benchmark_checks_ids_and_categories(tmp_path: Path) -> None:
    reviews = [_case("a", "concept", 1, 0)]
    benchmark = tmp_path / "benchmark.json"
    benchmark.write_text(json.dumps({
        "cases": [{"id": "a", "benchmark_category": "concept"}],
    }), encoding="utf-8")
    MODULE.validate_against_benchmark(reviews, benchmark)
    reviews[0]["category"] = "aggregate"
    with pytest.raises(ValueError, match="wrong_category"):
        MODULE.validate_against_benchmark(reviews, benchmark)
