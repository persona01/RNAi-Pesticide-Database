"""Merge one documented benchmark replacement into completed Assistant runs."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--v16-base", type=Path, required=True)
    parser.add_argument("--v16-replacement", type=Path, action="append", required=True)
    parser.add_argument("--v16-output", type=Path, required=True)
    parser.add_argument("--no-tool-base", type=Path, required=True)
    parser.add_argument("--no-tool-replacement", type=Path, action="append", required=True)
    parser.add_argument("--no-tool-output", type=Path, required=True)
    parser.add_argument(
        "--replacement-map", action="append", required=True, metavar="OLD:NEW",
        help="Documented old/new case ID mapping; may be repeated.",
    )
    args = parser.parse_args()

    benchmark = _read(args.benchmark)
    ordered_ids = [case["id"] for case in benchmark["cases"]]
    if len(ordered_ids) != 50 or len(set(ordered_ids)) != 50:
        raise ValueError("corrected benchmark must contain 50 unique IDs")
    replacements = dict(item.split(":", 1) for item in args.replacement_map)
    removed_ids = set(replacements)
    added_ids = set(replacements.values())
    if removed_ids & set(ordered_ids) or not added_ids <= set(ordered_ids):
        raise ValueError("benchmark replacement IDs do not match requested merge")

    v16_base = _read(args.v16_base)
    replacement_results = [
        item
        for path in args.v16_replacement
        for item in _read(path).get("results", [])
    ]
    if {item.get("id") for item in replacement_results} != added_ids:
        raise ValueError("V16 replacement reports must contain exactly the added IDs")
    v16_by_id = {item["id"]: item for item in v16_base["results"] if item["id"] not in removed_ids}
    v16_by_id.update({item["id"]: item for item in replacement_results})
    if set(v16_by_id) != set(ordered_ids):
        raise ValueError("V16 merged result IDs do not match benchmark")
    v16_results = [v16_by_id[case_id] for case_id in ordered_ids]

    # Reuse the established runner's authoritative summary function.
    import importlib.util
    runner_path = (
        Path(__file__).resolve().parents[2]
        / "tools"
        / "evaluation"
        / "assistant"
        / "run_ai_assistant_evidence_v16.py"
    )
    spec = importlib.util.spec_from_file_location("v16_runner", runner_path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load V16 runner")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    v16_report = {
        **v16_base,
        "generated_at": datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
        "summary": runner.summarize(v16_results),
        "results": v16_results,
        "benchmark_correction": {
            "reason": "excluded_expected_empty_result",
            "replacements": replacements,
            "unchanged_results_reused": 50 - len(replacements),
        },
    }
    _write(args.v16_output, v16_report)

    no_tool_base = _read(args.no_tool_base)
    no_tool_replacement = [item for path in args.no_tool_replacement for item in _read(path)]
    if {item.get("id") for item in no_tool_replacement} != added_ids:
        raise ValueError("no-tool replacement reports must contain exactly the added IDs")
    no_tool_by_id = {item["id"]: item for item in no_tool_base if item["id"] not in removed_ids}
    no_tool_by_id.update({item["id"]: item for item in no_tool_replacement})
    if set(no_tool_by_id) != set(ordered_ids):
        raise ValueError("no-tool merged result IDs do not match benchmark")
    no_tool_results = [no_tool_by_id[case_id] for case_id in ordered_ids]
    _write(args.no_tool_output, no_tool_results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
