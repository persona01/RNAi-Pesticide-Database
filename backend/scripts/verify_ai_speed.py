from __future__ import annotations

import argparse
from collections import defaultdict
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
sys.path.append(str(BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from scripts.report_ai_flow import trace_question  # noqa: E402


CASES_PATH = SCRIPT_DIR.parent.parent / "docs" / "query_test" / "ai_speed_probe_cases.json"
DEFAULT_OUTPUT_PATH = SCRIPT_DIR / "ai_speed_probe_results.json"

STAGE_GROUPS = {
    "route": {"route_intent", "multi_task_gate", "multi_task_decompose"},
    "retrieval": {
        "extract_hints",
        "retrieve_context",
        "resolve_scope",
        "build_skeleton",
        "clarification_gate",
        "deterministic_plan",
        "validate_and_fix_plan",
        "validate_plan",
        "parse_planner_output",
        "merge_skeleton_and_plan",
    },
    "db": {"execute_plan"},
    "llm": {"planner_llm", "answer_llm"},
    "synthesis": {"summarize_single", "normalize_multi", "summarize_multi"},
}


def load_cases() -> list[dict[str, Any]]:
    with CASES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return float(values[0])
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return float(ordered[f])
    d0 = ordered[f] * (c - k)
    d1 = ordered[c] * (k - f)
    return float(d0 + d1)


def summarize(values: list[float]) -> dict[str, float]:
    if not values:
        return {"count": 0, "min": 0.0, "max": 0.0, "mean": 0.0, "median": 0.0, "p95": 0.0}
    return {
        "count": len(values),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "mean": round(statistics.fmean(values), 2),
        "median": round(statistics.median(values), 2),
        "p95": round(percentile(values, 0.95), 2),
    }


def collect_step_durations(report: dict[str, Any]) -> dict[str, float]:
    durations: dict[str, float] = defaultdict(float)

    def ingest(step_list: list[dict[str, Any]]) -> None:
        for step in step_list:
            name = step.get("name")
            if not name:
                continue
            durations[name] += float(step.get("duration_ms") or 0.0)

    ingest(report.get("steps", []))
    for subtask in report.get("subtasks", []):
        ingest(subtask.get("steps", []))
    return dict(durations)


def summarize_stages(step_durations: dict[str, float]) -> dict[str, float]:
    return {
        stage: round(sum(step_durations.get(name, 0.0) for name in names), 2)
        for stage, names in STAGE_GROUPS.items()
    }


def run_case(case: dict[str, Any], *, runs: int, warmup: int) -> dict[str, Any]:
    question = case["question"]
    session_key_base = case["id"].lower()
    records = []
    stage_records: list[dict[str, float]] = []
    last_response: dict[str, Any] | None = None
    last_report: dict[str, Any] | None = None

    for i in range(warmup + runs):
        start = time.perf_counter()
        report = trace_question(question, f"{session_key_base}-{i}")
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        if i >= warmup:
            records.append(elapsed_ms)
            stage_records.append(summarize_stages(collect_step_durations(report)))
        last_report = report
        last_response = last_report.get("final", {})

    final = last_response or {}
    metadata = final.get("metadata", {}) or {}
    stages = stage_records[-1] if stage_records else {}
    return {
        "id": case["id"],
        "tier": case["tier"],
        "question": question,
        "expected_route": case["expected_route"],
        "expected_shape": case["expected_shape"],
        "expected_tables": case.get("expected_tables", []),
        "latency_band_ms": case.get("latency_band_ms", []),
        "actual_route_intent": (last_report or {}).get("stages", {}).get("intent"),
        "actual_shape": (
            (last_report or {}).get("subtasks", [{}])[0].get("skeleton", {}).get("operation")
            if (last_report or {}).get("subtasks")
            else None
        ) or (final.get("metadata", {}) or {}).get("shape") or final.get("mode"),
        "actual_tables": (
            (last_report or {}).get("subtasks", [{}])[0].get("skeleton", {}).get("tables", [])
            if (last_report or {}).get("subtasks")
            else []
        ),
        "response_mode": final.get("mode"),
        "response_intent": final.get("intent"),
        "response_answer_mode": metadata.get("answer_mode"),
        "response_error": final.get("error"),
        "latencies_ms": records,
        "stats": summarize(records),
        "stage_runs": stage_records,
        "stage_stats": {stage: summarize([item.get(stage, 0.0) for item in stage_records]) for stage in STAGE_GROUPS},
        "last_stage_breakdown_ms": stages,
    }


def group_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    tiers: dict[int, list[float]] = {}
    for item in results:
        tiers.setdefault(int(item["tier"]), []).extend(item.get("latencies_ms", []))
    return {f"tier_{tier}": summarize(values) for tier, values in sorted(tiers.items())}


def stage_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_stage: dict[str, list[float]] = {stage: [] for stage in STAGE_GROUPS}
    for item in results:
        for stage in STAGE_GROUPS:
            for run_breakdown in item.get("stage_runs", []):
                by_stage[stage].append(run_breakdown.get(stage, 0.0))
    return {stage: summarize(values) for stage, values in by_stage.items()}


def main() -> int:
    if not (os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")):
        print("Error: DEEPSEEK_API_KEY or OPENAI_API_KEY is required.")
        return 1

    parser = argparse.ArgumentParser(description="Run AI assistant speed probes.")
    parser.add_argument("--runs", type=int, default=1, help="Measured runs per probe.")
    parser.add_argument("--warmup", type=int, default=0, help="Warmup runs per probe that are not recorded.")
    parser.add_argument("--case-id", action="append", help="Optional case id filter. May be repeated.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH, help="Output JSON path.")
    args = parser.parse_args()

    cases = load_cases()
    if args.case_id:
        allowed = {case_id.upper() for case_id in args.case_id}
        cases = [case for case in cases if case["id"].upper() in allowed]

    if not cases:
        print("No cases selected.")
        return 1

    results = [run_case(case, runs=max(args.runs, 1), warmup=max(args.warmup, 0)) for case in cases]
    tier_summary = group_stats(results)
    all_latencies = [lat for item in results for lat in item.get("latencies_ms", [])]
    overall = summarize(all_latencies)

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "case_count": len(results),
        "runs_per_case": max(args.runs, 1),
        "warmup_runs": max(args.warmup, 0),
        "overall": overall,
        "tiers": tier_summary,
        "stages": stage_stats(results),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"AI speed probe: {len(results)} cases, {overall['count']} measured runs")
    print(
        "Overall latency ms "
        f"min={overall['min']} median={overall['median']} mean={overall['mean']} p95={overall['p95']} max={overall['max']}"
    )
    for tier_name, stats in tier_summary.items():
        print(
            f"{tier_name}: count={stats['count']} min={stats['min']} "
            f"median={stats['median']} mean={stats['mean']} p95={stats['p95']} max={stats['max']}"
        )

    for stage_name, stats in payload["stages"].items():
        print(
            f"{stage_name}: count={stats['count']} min={stats['min']} "
            f"median={stats['median']} mean={stats['mean']} p95={stats['p95']} max={stats['max']}"
        )

    for item in results:
        print(
            f"[{item['id']}] tier={item['tier']} "
            f"route={item['actual_route_intent']} shape={item['actual_shape']} "
            f"mode={item['response_mode']} latency_ms={item['stats']['mean']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
