"""Reuse exact initial outputs and prepare incremental dual-benchmark runs."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "paper_evaluation" / "initial-v1.0.0" / "ai_assistant"
DUAL = BASE / "dual_english_v2"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _results_by_id(payload: dict[str, Any] | list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    items = payload if isinstance(payload, list) else payload.get("results", [])
    return {str(item["id"]): item for item in items}


def _run_payload(cases: list[dict[str, Any]]) -> dict[str, Any]:
    groups = Counter(str(case.get("group") or "revised") for case in cases)
    return {
        "schema_version": "assistant-incremental-cases-v2",
        "case_count": len(cases),
        "groups": dict(groups),
        "runner_requirements": {
            "capacity_stress": False,
            "workers": [1],
            "suite_timeout_seconds": None,
            "write_result_after_each_case": True,
            "print_completed_case_id": True,
        },
        "common_forbidden": {},
        "cases": cases,
    }


def assemble_set(
    benchmark: dict[str, Any], initial_benchmark: dict[str, Any],
    initial_v16: dict[str, Any] | list[dict[str, Any]],
    initial_no_tool: dict[str, Any] | list[dict[str, Any]],
) -> dict[str, Any]:
    initial_questions = {str(c["id"]): str(c["question"]) for c in initial_benchmark["cases"]}
    v16_by_id = _results_by_id(initial_v16)
    no_tool_by_id = _results_by_id(initial_no_tool)
    reused_v16, reused_no_tool, incremental, audit = [], [], [], []
    for case in benchmark["cases"]:
        case_id, question = str(case["id"]), str(case["question"])
        if case.get("result_origin") == "initial_official_run":
            checks = {
                "initial_question_exact": initial_questions.get(case_id) == question,
                "v16_question_exact": str(v16_by_id.get(case_id, {}).get("question")) == question,
                "no_tool_question_exact": str(no_tool_by_id.get(case_id, {}).get("question")) == question,
            }
            if not all(checks.values()):
                raise ValueError(f"unsafe reuse for {case_id}: {checks}")
            reused_v16.append(v16_by_id[case_id])
            reused_no_tool.append(no_tool_by_id[case_id])
            audit.append({"id": case_id, "action": "reused", "checks": checks})
        else:
            incremental.append(case)
            audit.append({"id": case_id, "action": case.get("result_origin", "new_run")})
    return {
        "reused_v16": {"contract": "ai-assistant-v16-evidence-report", "results": reused_v16},
        "reused_no_tool": {"contract": "no-tool-assistant-baseline", "results": reused_no_tool},
        "incremental": _run_payload(incremental),
        "reuse_audit": audit,
    }


def merge_completed_set(
    benchmark: dict[str, Any], reused_v16: dict[str, Any], reused_no_tool: dict[str, Any],
    incremental_v16: dict[str, Any], incremental_no_tool: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    v16 = {**_results_by_id(reused_v16), **_results_by_id(incremental_v16)}
    no_tool = {**_results_by_id(reused_no_tool), **_results_by_id(incremental_no_tool)}
    ordered_v16, ordered_no_tool, missing = [], [], []
    for case in benchmark["cases"]:
        case_id, question = str(case["id"]), str(case["question"])
        for system, index in (("v16", v16), ("no_tool", no_tool)):
            result = index.get(case_id)
            if result is None:
                missing.append(f"{system}:{case_id}")
                continue
            if str(result.get("question")) != question:
                raise ValueError(f"completed output question mismatch for {system}:{case_id}")
        if case_id in v16:
            ordered_v16.append(v16[case_id])
        if case_id in no_tool:
            ordered_no_tool.append(no_tool[case_id])
    return (
        {"contract": "ai-assistant-v16-evidence-report", "results": ordered_v16},
        ordered_no_tool,
        missing,
    )


def apply_technical_retries(
    original_run: dict[str, Any], retry_run: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Overlay only successful retries of HTTP 429 failures and retain an audit."""
    original_results = list(original_run.get("results", []))
    original_by_id = _results_by_id(original_run)
    replacements: dict[str, dict[str, Any]] = {}
    audit: list[dict[str, Any]] = []
    for retry in retry_run.get("results", []):
        case_id = str(retry["id"])
        original = original_by_id.get(case_id)
        if original is None:
            raise ValueError(f"technical retry has no original result: {case_id}")
        original_error = original.get("error") or {}
        is_429 = (
            isinstance(original_error, dict)
            and str(original_error.get("type")) == "HTTPError"
            and "429" in str(original_error.get("message"))
        )
        if not is_429:
            raise ValueError(f"retry is not an original HTTP 429 failure: {case_id}")
        if str(original.get("question")) != str(retry.get("question")):
            raise ValueError(f"technical retry question mismatch: {case_id}")
        if not retry.get("ok") or retry.get("error"):
            raise ValueError(f"technical retry did not succeed: {case_id}")
        replacements[case_id] = retry
        audit.append({
            "id": case_id,
            "formal_result": "successful_retry",
            "original_result": original,
            "retry_result": retry,
        })
    overlaid = [replacements.get(str(item["id"]), item) for item in original_results]
    payload = dict(original_run)
    payload["results"] = overlaid
    return payload, audit


def write_review_packets(
    set_dir: Path, benchmark: dict[str, Any], combined_v16: dict[str, Any],
    combined_no_tool: list[dict[str, Any]],
) -> None:
    v16 = _results_by_id(combined_v16)
    no_tool = _results_by_id(combined_no_tool)
    cases_dir = set_dir / "review_packets" / "cases"
    for case in benchmark["cases"]:
        case_id = str(case["id"])
        case_dir = cases_dir / case_id
        case_dir.mkdir(parents=True, exist_ok=True)
        case_payload = {
            "schema_version": "assistant-review-case-v2",
            "case_id": case_id,
            "question": case["question"],
            "category": case["benchmark_category"],
            "benchmark_suite": case["benchmark_suite"],
            "result_origin": case["result_origin"],
        }
        system_payload = {
            "schema_version": "assistant-review-system-outputs-v2",
            "visibility_boundary": "complete_saved_user_response_including_data_results",
            "systems": {
                "v16": v16.get(case_id),
                "no_tool": no_tool.get(case_id),
            },
        }
        (case_dir / "case.json").write_text(
            json.dumps(case_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (case_dir / "system_outputs.json").write_text(
            json.dumps(system_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dual-dir", type=Path, default=DUAL)
    args = parser.parse_args(argv)
    initial_benchmark = _load(BASE / "benchmark_50.json")
    initial_v16 = _load(BASE / "v16_official_run_final.json")
    initial_no_tool = _load(BASE / "no_tool_official_run_final.json")
    summary = {}
    for stem in ("natural_language", "diagnostic_challenge"):
        benchmark = _load(args.dual_dir / f"{stem}_50.json")
        assembled = assemble_set(benchmark, initial_benchmark, initial_v16, initial_no_tool)
        set_dir = args.dual_dir / stem
        set_dir.mkdir(parents=True, exist_ok=True)
        outputs = {
            "reused_v16.json": assembled["reused_v16"],
            "reused_no_tool.json": assembled["reused_no_tool"],
            "incremental_cases.json": assembled["incremental"],
            "reuse_audit.json": assembled["reuse_audit"],
        }
        for filename, payload in outputs.items():
            (set_dir / filename).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        summary[stem] = {
            "reused": len(assembled["reused_v16"]["results"]),
            "incremental": assembled["incremental"]["case_count"],
        }
        # The legacy filename contains results from a stale Docker image and is
        # retained only for environment-drift diagnosis. Paper results must be
        # assembled from the current source tree and entity-index runtime.
        v16_run = set_dir / "incremental_current_v16_run.json"
        no_tool_run = set_dir / "incremental_no_tool_run.json"
        if v16_run.exists() and no_tool_run.exists():
            current_v16 = _load(v16_run)
            retry_run = set_dir / "technical_retry_v16_run.json"
            if retry_run.exists():
                current_v16, retry_audit = apply_technical_retries(current_v16, _load(retry_run))
                (set_dir / "technical_retry_audit.json").write_text(
                    json.dumps(retry_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                summary[stem]["successful_technical_retries"] = len(retry_audit)
            combined_v16, combined_no_tool, missing = merge_completed_set(
                benchmark,
                assembled["reused_v16"],
                assembled["reused_no_tool"],
                current_v16,
                _load(no_tool_run),
            )
            (set_dir / "combined_v16.json").write_text(
                json.dumps(combined_v16, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            (set_dir / "combined_no_tool.json").write_text(
                json.dumps(combined_no_tool, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            write_review_packets(set_dir, benchmark, combined_v16, combined_no_tool)
            summary[stem].update({
                "combined_v16": len(combined_v16["results"]),
                "combined_no_tool": len(combined_no_tool),
                "missing_outputs": missing,
            })
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
