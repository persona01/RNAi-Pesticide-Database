"""Compute non-LLM coverage metrics for paired natural-language runs.

The natural-language benchmark has no item-level answer gold.  This script
therefore does not claim semantic correctness or row-level recall.  It uses
three observable, model-independent components per case:

* response: a non-error answer was emitted;
* task path: the system selected a concept/out-of-scope path or executed a
  database path as appropriate for the benchmark category;
* evidence: answer text for non-database tasks, or a successful query/database
  source marker for database tasks.

"Fully correct", "partially correct", and "recall" in the output are thus
automated task-coverage proxies.  No GPT judge, reference answer, V16 tool
contract, or case-specific question branch is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping


DB_CATEGORIES = {
    "simple_multitask",
    "normalization",
    "single_entity",
    "single_field",
    "aggregate",
    "cross_table",
}
def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cases(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("case payload must contain cases")
    return [case for case in cases if isinstance(case, dict)]


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        for key in ("content", "answer", "text", "markdown"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return text.strip()
    return ""


def _direct_components(case: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, bool]:
    category = str(case.get("benchmark_category") or "")
    answer = _text(result.get("answer"))
    response = bool(answer) and not result.get("technical_error")
    mode = str(result.get("mode") or "")
    if category == "concept":
        path = mode == "concept"
        evidence = bool(answer)
    elif category == "out_of_scope":
        path = mode == "out_of_scope"
        evidence = bool(answer)
    elif category in DB_CATEGORIES:
        path = mode == "database"
        queries = result.get("queries") if isinstance(result.get("queries"), list) else []
        evidence = any(item.get("status") in {"ok", "success"} for item in queries if isinstance(item, dict))
    else:
        path = False
        evidence = False
    return {"response": response, "task_path": path, "evidence": evidence}


def _v16_components(case: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, bool]:
    category = str(case.get("benchmark_category") or "")
    payload = result.get("terminal_payload") if isinstance(result.get("terminal_payload"), dict) else {}
    terminal = str(result.get("actual_terminal") or "")
    answer = _text(payload.get("content") or payload.get("answer") or payload.get("message"))
    response = terminal not in {"", "error"} and bool(answer)
    sources = payload.get("sources") if isinstance(payload.get("sources"), list) else []
    database_sources = [
        source for source in sources
        if isinstance(source, Mapping) and source.get("type") == "database"
    ]
    data_results = payload.get("data_results")
    has_database_evidence = bool(database_sources) or (
        isinstance(data_results, list) and bool(data_results)
    )
    if category in {"concept", "out_of_scope"}:
        path = not has_database_evidence and response
        evidence = bool(answer)
    elif category in DB_CATEGORIES:
        # Do not inspect must_tools, must_tools_any, tool ordering, or the
        # runner's execution-contract status.  A database source marker or
        # returned data is sufficient evidence of the database path, matching
        # the Direct-SQL rule at the output/evidence layer.
        path = has_database_evidence
        evidence = has_database_evidence
    else:
        path = False
        evidence = False
    return {"response": response, "task_path": path, "evidence": evidence}


def _score(components: Mapping[str, bool]) -> dict[str, Any]:
    recalled = sum(bool(value) for value in components.values())
    total = len(components)
    if recalled == total:
        label = "fully_correct_proxy"
    elif recalled:
        label = "partially_correct_proxy"
    else:
        label = "uncovered"
    return {
        "components": dict(components),
        "recalled_components": recalled,
        "required_components": total,
        "component_recall": round(recalled / total, 6) if total else 0.0,
        "classification": label,
    }


def _aggregate(items: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(items)
    full = sum(item["classification"] == "fully_correct_proxy" for item in items)
    partial = sum(item["classification"] == "partially_correct_proxy" for item in items)
    return {
        "total": total,
        "fully_correct_count": full,
        "fully_correct_rate": round(full / total, 6) if total else 0.0,
        "partially_correct_count": partial,
        "partially_correct_rate": round(partial / total, 6) if total else 0.0,
        "uncovered_count": total - full - partial,
        "component_recall": round(
            sum(item["component_recall"] for item in items) / total, 6
        ) if total else 0.0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("direct", type=Path)
    parser.add_argument("v16", type=Path, nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    case_payload = _load(args.cases)
    benchmark_cases = {str(case["id"]): case for case in _cases(case_payload)}
    direct_payload = _load(args.direct)
    direct_by_id = {str(item["id"]): item for item in direct_payload.get("results", []) if isinstance(item, dict)}

    v16_by_id: dict[str, dict[str, Any]] = {}
    for path in args.v16:
        for item in _load(path).get("results", []):
            if isinstance(item, dict):
                v16_by_id[str(item["id"])] = item

    expected_ids = set(benchmark_cases)
    if set(direct_by_id) != expected_ids:
        raise ValueError("direct result IDs do not match the 40-case input")
    if set(v16_by_id) != expected_ids:
        missing = sorted(expected_ids - set(v16_by_id))
        extra = sorted(set(v16_by_id) - expected_ids)
        raise ValueError(f"V16 result IDs do not match: missing={missing}, extra={extra}")

    systems: dict[str, list[dict[str, Any]]] = {"direct_sql": [], "v16": []}
    detail: list[dict[str, Any]] = []
    for case_id in sorted(expected_ids):
        case = benchmark_cases[case_id]
        direct_score = _score(_direct_components(case, direct_by_id[case_id]))
        v16_score = _score(_v16_components(case, v16_by_id[case_id]))
        systems["direct_sql"].append(direct_score)
        systems["v16"].append(v16_score)
        detail.append({
            "id": case_id,
            "category": case.get("benchmark_category"),
            "direct_sql": direct_score,
            "v16": v16_score,
        })

    by_category: dict[str, dict[str, Any]] = {}
    categories = sorted({str(case.get("benchmark_category") or "") for case in benchmark_cases.values()})
    for category in categories:
        by_category[category] = {
            system: _aggregate([
                item[system] for item in detail if item["category"] == category
            ])
            for system in systems
        }

    output = {
        "schema_version": "natural-language-automated-coverage-metrics-v1",
        "semantic_gold_used": False,
        "gpt_independent_scoring_used": False,
        "metric_note": (
            "Fully/partially correct are deterministic task-coverage proxies. "
            "Recall is mean component recall over response, task_path, and evidence; "
            "it is not row-level database recall or semantic answer accuracy."
        ),
        "case_count": len(detail),
        "systems": {system: _aggregate(items) for system, items in systems.items()},
        "by_category": by_category,
        "cases": detail,
        "source_files": {
            "cases": {"path": str(args.cases), "sha256": _sha256(args.cases)},
            "direct_sql": [{"path": str(args.direct), "sha256": _sha256(args.direct)}],
            "v16": [{"path": str(path), "sha256": _sha256(path)} for path in args.v16],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "systems": output["systems"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
