"""Build an isolated natural-language remainder benchmark for a paired run.

This utility never changes the source benchmark.  It removes only the case IDs
already used by the preceding ten-question run and removes the obsolete
``correction`` terminal from the V16 runner contract.  The latter is a runner
compatibility normalization, not a change to the benchmark's source meaning.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("cases"), list):
        raise ValueError(f"invalid case payload: {path}")
    return value


def build(source: dict[str, Any], excluded: dict[str, Any]) -> dict[str, Any]:
    excluded_ids = {str(case["id"]) for case in excluded["cases"]}
    cases: list[dict[str, Any]] = []
    for original in source["cases"]:
        case = json.loads(json.dumps(original))
        if str(case["id"]) in excluded_ids:
            continue
        expected = case.get("expected")
        if isinstance(expected, dict) and isinstance(expected.get("terminal"), list):
            expected["terminal"] = [
                terminal
                for terminal in expected["terminal"]
                if terminal != "correction"
            ]
        cases.append(case)

    payload = {
        "schema_version": "assistant-natural-language-remainder-v1",
        "benchmark_name": "natural_language_remaining_40",
        "source_benchmark": str(source.get("benchmark_name") or "natural_language_50"),
        "excluded_benchmark": str(excluded.get("benchmark_name") or "unknown"),
        "excluded_case_ids": sorted(excluded_ids),
        "runner_requirements": dict(source.get("runner_requirements") or {}),
        "case_count": len(cases),
        "cases": cases,
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("excluded", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = build(_load(args.source), _load(args.excluded))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "output": str(args.output),
        "case_count": payload["case_count"],
        "excluded_case_ids": payload["excluded_case_ids"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
