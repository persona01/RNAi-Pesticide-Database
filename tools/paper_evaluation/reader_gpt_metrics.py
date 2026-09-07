"""Aggregate independent GPT reader-judgment JSON files into JSON and CSV.

This module only evaluates already completed judgments.  It neither creates
gold records nor calls a language model.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any


ENTITY_TYPES = ("strategy_category", "target_pest", "target_gene", "rna_type")
ERROR_TYPES = (
    "entity_omission",
    "non_experimental_entity_extraction",
    "cross_experiment_field_binding",
    "incorrect_merge",
    "incorrect_split",
    "unsupported_completion",
    "normalization_error",
)
COUNT_KEYS = ("tp", "fp", "fn")


def prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    """Return precision, recall, and F1, using zero for undefined ratios."""

    for name, value in (("tp", tp), ("fp", fp), ("fn", fn)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def _mapping(value: Any, location: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{location} must be an object")
    return value


def _list(value: Any, location: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{location} must be an array")
    return value


def _count(value: Any, location: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{location} must be an integer")
    if value < 0:
        raise ValueError(f"{location} must be non-negative")
    return value


def _counts(
    value: Any,
    location: str,
    *,
    uncertain: bool = False,
    require_uncertain: bool = False,
) -> dict[str, int]:
    source = _mapping(value, location)
    missing = [key for key in COUNT_KEYS if key not in source]
    if missing:
        raise ValueError(f"{location} is missing count(s): {', '.join(missing)}")
    if require_uncertain and "uncertain" not in source:
        raise ValueError(f"{location} is missing count: uncertain")
    result = {key: _count(source[key], f"{location}.{key}") for key in COUNT_KEYS}
    if uncertain:
        result["uncertain"] = _count(source.get("uncertain", 0), f"{location}.uncertain")
    return result


def validate_judgment(payload: Any, source: str = "judgment") -> dict[str, Any]:
    """Validate and normalize one judgment, returning a detached dictionary."""

    item = _mapping(payload, source)
    gold = _count(item.get("gold_record_count"), f"{source}.gold_record_count")
    ai = _count(item.get("ai_record_count"), f"{source}.ai_record_count")

    record = _counts(item.get("record_counts"), f"{source}.record_counts", uncertain=True)
    if record["tp"] > gold or record["tp"] > ai:
        raise ValueError(
            f"{source}.record_counts.tp cannot exceed gold_record_count or ai_record_count"
        )

    entity_source = _mapping(item.get("entity_counts"), f"{source}.entity_counts")
    if set(entity_source) != set(ENTITY_TYPES):
        raise ValueError(
            f"{source}.entity_counts must contain exactly: {', '.join(ENTITY_TYPES)}"
        )
    entities = {
        name: _counts(entity_source[name], f"{source}.entity_counts.{name}", uncertain=True)
        for name in ENTITY_TYPES
    }

    field_source = _mapping(item.get("field_counts"), f"{source}.field_counts")
    fields = {
        str(name): _counts(
            counts,
            f"{source}.field_counts.{name}",
            uncertain=True,
            require_uncertain=True,
        )
        for name, counts in field_source.items()
    }
    if any(not name for name in fields):
        raise ValueError(f"{source}.field_counts field names must be non-empty")

    normalization_source = _mapping(item.get("normalization"), f"{source}.normalization")
    normalization = {
        key: _count(normalization_source.get(key), f"{source}.normalization.{key}")
        for key in ("correct", "total", "uncertain")
    }
    if normalization["correct"] > normalization["total"]:
        raise ValueError(f"{source}.normalization.correct cannot exceed total")

    error_source = _mapping(item.get("error_types"), f"{source}.error_types")
    if set(error_source) != set(ERROR_TYPES):
        raise ValueError(f"{source}.error_types must contain the fixed seven-category taxonomy")
    errors = {name: _count(error_source[name], f"{source}.error_types.{name}") for name in ERROR_TYPES}

    if "paper_index" not in item:
        raise ValueError(f"{source}.paper_index is required for traceability")
    paper_index = item["paper_index"]
    if isinstance(paper_index, (dict, list)) or paper_index is None or str(paper_index) == "":
        raise ValueError(f"{source}.paper_index must be a non-empty scalar")
    file_sha256 = item.get("file_sha256")
    if not isinstance(file_sha256, str) or not file_sha256:
        raise ValueError(f"{source}.file_sha256 must be a non-empty string for traceability")

    trace = {
        name: _list(item.get(name), f"{source}.{name}")
        for name in ("record_matches", "judgments", "uncertain_items")
    }
    result = {
        "schema_version": item.get("schema_version"),
        "paper_index": paper_index,
        "file_sha256": file_sha256,
        "review_boundary": item.get("review_boundary"),
        "review_status": item.get("review_status"),
        "review_model": item.get("review_model"),
        "reviewed_at": item.get("reviewed_at"),
        "gold_record_count": gold,
        "ai_record_count": ai,
        "record_counts": record,
        "entity_counts": entities,
        "field_counts": fields,
        "normalization": normalization,
        "error_types": errors,
        **trace,
    }
    if "source_path" in item:
        result["source_path"] = item["source_path"]
    return result


def _sum_counts(items: Iterable[Mapping[str, int]], *, uncertain: bool = True) -> dict[str, int]:
    keys = (*COUNT_KEYS, "uncertain") if uncertain else COUNT_KEYS
    materialized = list(items)
    return {key: sum(item.get(key, 0) for item in materialized) for key in keys}


def _metric_counts(counts: Mapping[str, int]) -> dict[str, int | float]:
    return {**counts, **prf(counts["tp"], counts["fp"], counts["fn"])}


def _field_metrics(counts: Mapping[str, int]) -> dict[str, int | float]:
    metrics = _metric_counts(counts)
    metrics["completeness"] = counts["tp"] / (counts["tp"] + counts["fn"]) if counts["tp"] + counts["fn"] else 0.0
    metrics["unsupported_field_rate"] = counts["fp"] / (counts["tp"] + counts["fp"]) if counts["tp"] + counts["fp"] else 0.0
    return metrics


def aggregate_judgments(judgments: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate and aggregate one or more independent paper judgments."""

    if not judgments:
        raise ValueError("at least one judgment is required")
    papers = [validate_judgment(value, f"judgment[{index}]") for index, value in enumerate(judgments)]
    paper_ids = [str(paper["paper_index"]) for paper in papers]
    if len(set(paper_ids)) != len(paper_ids):
        raise ValueError("paper_index values must be unique")

    record_total = _sum_counts(paper["record_counts"] for paper in papers)
    entity_metrics = {
        entity: _metric_counts(_sum_counts(paper["entity_counts"][entity] for paper in papers))
        for entity in ENTITY_TYPES
    }
    core_entity_total = _sum_counts(
        paper["entity_counts"][entity]
        for paper in papers
        for entity in ENTITY_TYPES
    )
    field_names = sorted({name for paper in papers for name in paper["field_counts"]})
    field_metrics = {
        field: _field_metrics(
            _sum_counts(
                (paper["field_counts"].get(field, {"tp": 0, "fp": 0, "fn": 0, "uncertain": 0}) for paper in papers)
            )
        )
        for field in field_names
    }
    field_total = _sum_counts(
        counts for paper in papers for counts in paper["field_counts"].values()
    )
    normalization = {
        key: sum(paper["normalization"][key] for paper in papers)
        for key in ("correct", "total", "uncertain")
    }
    normalization["accuracy"] = (
        normalization["correct"] / normalization["total"] if normalization["total"] else 0.0
    )
    errors = {name: sum(paper["error_types"][name] for paper in papers) for name in ERROR_TYPES}

    paper_results = []
    for paper in papers:
        counts = paper["record_counts"]
        paper_fields = _sum_counts(paper["field_counts"].values())
        norm = dict(paper["normalization"])
        norm["accuracy"] = norm["correct"] / norm["total"] if norm["total"] else 0.0
        paper_results.append(
            {
                **paper,
                "record_metrics": _metric_counts(counts),
                "field_metrics": _field_metrics(paper_fields),
                "normalization_metrics": norm,
            }
        )

    return {
        "schema_version": "paper-grounded-reader-metrics-v1",
        "paper_count": len(papers),
        "overall": {
            "micro_record_prf": _metric_counts(record_total),
            "macro_record_f1": sum(paper["record_metrics"]["f1"] for paper in paper_results) / len(paper_results),
            "core_entity_micro_prf": _metric_counts(core_entity_total),
            "field_metrics": _field_metrics(field_total),
            "normalization": normalization,
        },
        "entities": entity_metrics,
        "fields": field_metrics,
        "error_types": errors,
        "papers": paper_results,
    }


CSV_COLUMNS = (
    "section", "name", "paper_index", "gold_record_count", "ai_record_count",
    "tp", "fp", "fn", "uncertain", "precision", "recall", "f1",
    "macro_f1", "completeness", "unsupported_field_rate", "correct", "total",
    "accuracy", "count", "file_sha256",
)


def _csv_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(section: str, name: str, values: Mapping[str, Any]) -> None:
        rows.append({"section": section, "name": name, **values})

    add("overall", "micro_record_prf", report["overall"]["micro_record_prf"])
    add("overall", "macro_record_f1", {"macro_f1": report["overall"]["macro_record_f1"]})
    add("overall", "core_entity_micro_prf", report["overall"]["core_entity_micro_prf"])
    add("overall", "field_metrics", report["overall"]["field_metrics"])
    add("overall", "normalization", report["overall"]["normalization"])
    for name, values in report["entities"].items():
        add("entity", name, values)
    for name, values in report["fields"].items():
        add("field", name, values)
    for name, count in report["error_types"].items():
        add("error_type", name, {"count": count})
    for paper in report["papers"]:
        add(
            "paper",
            str(paper["paper_index"]),
            {
                "paper_index": paper["paper_index"],
                "gold_record_count": paper["gold_record_count"],
                "ai_record_count": paper["ai_record_count"],
                "file_sha256": paper["file_sha256"],
                **paper["record_metrics"],
                "completeness": paper["field_metrics"]["completeness"],
                "unsupported_field_rate": paper["field_metrics"]["unsupported_field_rate"],
                "correct": paper["normalization_metrics"]["correct"],
                "total": paper["normalization_metrics"]["total"],
                "accuracy": paper["normalization_metrics"]["accuracy"],
            },
        )
    return rows


def write_outputs(report: Mapping[str, Any], json_path: Path, csv_path: Path) -> None:
    """Write a report to UTF-8 JSON and a long-form UTF-8 CSV."""

    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(_csv_rows(report))


def load_judgments(paths: Sequence[Path]) -> list[dict[str, Any]]:
    payloads = []
    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read judgment JSON {path}: {exc}") from exc
        validated = validate_judgment(payload, str(path))
        validated["source_path"] = str(path.resolve())
        payloads.append(validated)
    return payloads


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="independent judgment JSON file(s)")
    parser.add_argument("--output-json", "--json-out", required=True, type=Path)
    parser.add_argument("--output-csv", "--csv-out", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = aggregate_judgments(load_judgments(args.inputs))
        write_outputs(report, args.output_json, args.output_csv)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
