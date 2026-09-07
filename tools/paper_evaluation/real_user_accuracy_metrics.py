"""Aggregate v2 real-user answer reviews without rerunning either system."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping


SYSTEMS = ("v16", "no_tool")
ALLOWED_SCORES = {0.0, 0.25, 0.5, 0.75, 1.0}
CATEGORIES = (
    "concept", "simple_multitask", "normalization", "single_entity",
    "single_field", "aggregate", "cross_table", "out_of_scope",
)


def _load(path: Path) -> Mapping[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping):
        raise ValueError(f"{path} must contain an object")
    return payload


def load_reviews(paths: Iterable[Path]) -> list[dict[str, Any]]:
    reviews: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in paths:
        payload = _load(path)
        items = payload.get("reviewed_cases")
        if not isinstance(items, list):
            raise ValueError(f"{path}.reviewed_cases must be an array")
        for raw in items:
            if not isinstance(raw, Mapping):
                raise ValueError(f"{path} contains a non-object case")
            case_id = raw.get("case_id")
            category = raw.get("category")
            systems = raw.get("systems")
            if not isinstance(case_id, str) or not case_id or case_id in seen:
                raise ValueError(f"duplicate or invalid case_id: {case_id!r}")
            if category not in CATEGORIES:
                raise ValueError(f"{case_id}: invalid category {category!r}")
            if not isinstance(systems, Mapping) or set(systems) != set(SYSTEMS):
                raise ValueError(f"{case_id}: systems must be exactly {SYSTEMS}")
            normalized = dict(raw)
            normalized.setdefault("source_files", [
                f"review_packets_final/cases/{case_id}/gold_final.json",
                f"review_packets_final/cases/{case_id}/system_outputs.json",
            ])
            normalized_systems: dict[str, Any] = {}
            for system in SYSTEMS:
                result = systems[system]
                if not isinstance(result, Mapping):
                    raise ValueError(f"{case_id}.{system} must be an object")
                score = result.get("score")
                if isinstance(score, bool) or not isinstance(score, (int, float)):
                    raise ValueError(f"{case_id}.{system}.score must be numeric")
                score = float(score)
                if score not in ALLOWED_SCORES:
                    raise ValueError(f"{case_id}.{system}.score must be one of {sorted(ALLOWED_SCORES)}")
                normalized_systems[system] = {
                    key: value for key, value in result.items() if key != "success"
                }
                normalized_systems[system]["score"] = score
            normalized["systems"] = normalized_systems
            reviews.append(normalized)
            seen.add(case_id)
    return sorted(reviews, key=lambda item: item["case_id"])


def _summarize(reviews: list[Mapping[str, Any]], system: str) -> dict[str, Any]:
    scores = [float(item["systems"][system]["score"]) for item in reviews]
    counts = Counter(scores)
    count = len(scores)
    score_sum = sum(scores)
    usable = sum(score >= 0.5 for score in scores)
    strict = sum(score >= 0.75 for score in scores)
    full = counts[1.0]
    partial = counts[0.25] + counts[0.5]
    return {
        "case_count": count,
        "score_sum": score_sum,
        "mean_score": score_sum / count if count else 0.0,
        "usable_success_count": usable,
        "usable_success_rate": usable / count if count else 0.0,
        "strict_success_count": strict,
        "strict_success_rate": strict / count if count else 0.0,
        "fully_correct_count": full,
        "fully_correct_rate": full / count if count else 0.0,
        "partially_useful": partial,
        "partially_useful_rate": partial / count if count else 0.0,
        "unusable": counts[0.0],
        "score_distribution": {str(score): counts[score] for score in sorted(ALLOWED_SCORES)},
    }


def aggregate(reviews: list[dict[str, Any]], expected_count: int | None = 50) -> dict[str, Any]:
    if expected_count is not None and len(reviews) != expected_count:
        raise ValueError(f"expected {expected_count} cases, found {len(reviews)}")
    categories = Counter(item["category"] for item in reviews)
    return {
        "schema_version": "real-user-accuracy-metrics-v3",
        "case_count": len(reviews),
        "score_scale": [0, 0.25, 0.5, 0.75, 1],
        "thresholds": {
            "usable": 0.5,
            "strict": 0.75,
            "fully_correct": 1.0,
        },
        "systems": {
            system: {
                "overall": _summarize(reviews, system),
                "by_category": {
                    category: _summarize(
                        [item for item in reviews if item["category"] == category], system
                    )
                    for category in CATEGORIES
                },
            }
            for system in SYSTEMS
        },
        "category_counts": {category: categories[category] for category in CATEGORIES},
    }


def validate_against_benchmark(reviews: list[Mapping[str, Any]], benchmark_path: Path) -> None:
    payload = _load(benchmark_path)
    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("benchmark.cases must be an array")
    expected = {
        item.get("id"): item.get("benchmark_category")
        for item in cases if isinstance(item, Mapping)
    }
    actual = {item["case_id"]: item["category"] for item in reviews}
    if actual != expected:
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        wrong = sorted(key for key in set(actual) & set(expected) if actual[key] != expected[key])
        raise ValueError(f"review/benchmark mismatch: missing={missing}, extra={extra}, wrong_category={wrong}")


def write_outputs(
    reviews: list[dict[str, Any]], metrics: Mapping[str, Any], output_json: Path,
    output_csv: Path, combined_review: Path,
) -> None:
    output_json.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    combined_review.write_text(json.dumps({
        "schema_version": "real-user-review-v2",
        "rubric_file": "real_user_gold_standard.md",
        "source_runs": ["v16_official_run_final.json", "no_tool_official_run_final.json"],
        "reran_tested_systems": False,
        "reviewed_cases": reviews,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=(
            "system", "scope", "category", "case_count", "mean_score",
            "usable_success_count", "usable_success_rate",
            "strict_success_count", "strict_success_rate",
            "fully_correct_count", "fully_correct_rate",
            "partially_useful", "partially_useful_rate", "unusable",
        ))
        writer.writeheader()
        for system in SYSTEMS:
            blocks = [("overall", "all", metrics["systems"][system]["overall"])]
            blocks.extend(
                ("category", category, values)
                for category, values in metrics["systems"][system]["by_category"].items()
            )
            for scope, category, values in blocks:
                writer.writerow({"system": system, "scope": scope, "category": category, **{
                    key: values[key] for key in writer.fieldnames if key not in {"system", "scope", "category"}
                }})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("reviews", nargs="+", type=Path)
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--output-csv", required=True, type=Path)
    parser.add_argument("--combined-review", required=True, type=Path)
    parser.add_argument("--benchmark", required=True, type=Path)
    args = parser.parse_args()
    reviews = load_reviews(args.reviews)
    validate_against_benchmark(reviews, args.benchmark)
    metrics = aggregate(reviews)
    write_outputs(reviews, metrics, args.output_json, args.output_csv, args.combined_review)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
