"""Aggregate reviewed dual-benchmark scores using one threshold contract."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


SCORES = {0.0, 0.25, 0.5, 0.75, 1.0}


def summarize(reviews: list[dict[str, Any]], system: str) -> dict[str, Any]:
    values = [float(item["systems"][system]["score"]) for item in reviews]
    for value in values:
        if value not in SCORES:
            raise ValueError(f"invalid score {value}")
    categories = sorted({str(item["category"]) for item in reviews})

    def one(items: list[dict[str, Any]]) -> dict[str, Any]:
        scores = [float(item["systems"][system]["score"]) for item in items]
        tags = Counter(
            tag
            for item in items
            for tag in item["systems"][system].get("error_tags", [])
        )
        count = len(scores)
        return {
            "case_count": count,
            "mean_score": sum(scores) / count if count else 0.0,
            "usable_success_count": sum(score >= 0.5 for score in scores),
            "usable_success_rate": sum(score >= 0.5 for score in scores) / count if count else 0.0,
            "strict_success_count": sum(score >= 0.75 for score in scores),
            "strict_success_rate": sum(score >= 0.75 for score in scores) / count if count else 0.0,
            "fully_correct_count": sum(score == 1.0 for score in scores),
            "fully_correct_rate": sum(score == 1.0 for score in scores) / count if count else 0.0,
            "partially_usable": sum(score in {0.25, 0.5} for score in scores),
            "unusable": sum(score == 0.0 for score in scores),
            "error_tags": dict(tags),
        }

    return {
        "overall": one(reviews),
        "by_category": {
            category: one([item for item in reviews if item["category"] == category])
            for category in categories
        },
    }


def aggregate(payload: dict[str, Any]) -> dict[str, Any]:
    suite = str(payload["benchmark_suite"])
    label = "researcher-facing usability" if suite == "natural_language" else "diagnostic challenge performance"
    reviews = payload["reviewed_cases"]
    return {
        "schema_version": "assistant-dual-metrics-v3",
        "thresholds": {
            "usable": 0.5,
            "strict": 0.75,
            "fully_correct": 1.0,
        },
        "benchmark_suite": suite,
        "report_label": label,
        "case_count": len(reviews),
        "systems": {
            system: summarize(reviews, system)
            for system in ("v16", "no_tool")
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--csv-out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = aggregate(json.loads(args.review.read_text(encoding="utf-8")))
    args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = []
    for system, system_data in result["systems"].items():
        for category, metrics in (("all", system_data["overall"]), *system_data["by_category"].items()):
            rows.append({"suite": result["benchmark_suite"], "system": system, "category": category, **metrics})
    with args.csv_out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
