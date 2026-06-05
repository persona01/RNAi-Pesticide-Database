"""AI Assistant Speed Probe Runner

Runs 30 test cases against the backend API and measures per-stage latency.
Outputs results to ai_speed_probe_results_v2.json.

Usage:
    python scripts/ai_speed_probe_runner.py [--runs N] [--warmup N] [--base-url URL]
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

_CASES_PATH = Path(__file__).resolve().parent / "ai_speed_probe_cases_v2.json"
_DEFAULT_BASE = "http://127.0.0.1:5000"
_GENERIC_INTERNAL_ERROR = "I encountered an error while processing your request."


def load_cases():
    data = json.loads(_CASES_PATH.read_text(encoding="utf-8"))
    return data["cases"]


def _body_error(body: dict, http_status: int) -> str | None:
    if http_status != 200:
        return body.get("error") or f"HTTP {http_status}"
    if body.get("error"):
        return str(body.get("error"))
    if body.get("error_code") or body.get("code"):
        return str(body.get("error_code") or body.get("code"))
    content = str(body.get("content") or body.get("message") or "")
    if content.startswith(_GENERIC_INTERNAL_ERROR):
        return "internal_error_text"
    if body.get("mode") == "error":
        return "mode_error"
    return None


def _actual_route(result: dict | None) -> str | None:
    if not result:
        return None
    metadata = result.get("metadata") or {}
    if metadata.get("capability"):
        return metadata.get("capability")
    plan = metadata.get("plan_summary") or result.get("plan_summary") or {}
    if plan.get("tool") == "sql_query":
        return "database_query"
    answer_mode = metadata.get("answer_mode")
    if answer_mode in {"sql_result", "multi_sql_result"}:
        return "database_query"
    if answer_mode == "product_help":
        return "product_help"
    if answer_mode in {"concept_answer", "llm_plan_text"}:
        return "concept_answer"
    if result.get("response_intent") == "ui_route":
        return "frontend_navigation"
    return None


def _route_check(case: dict, result: dict | None) -> tuple[bool, str]:
    if not result:
        return False, "no_result"
    expected_route = case.get("expected_route")
    expected_tool = case.get("expected_tool")
    expected_tables = set(case.get("expected_tables") or [])
    metadata = result.get("metadata") or {}
    plan = metadata.get("plan_summary") or result.get("plan_summary") or {}
    answer_mode = metadata.get("answer_mode")
    actual_route = _actual_route(result)

    if expected_tool == "sql_query":
        has_sql_result = (
            plan.get("tool") == "sql_query"
            or answer_mode in {"sql_result", "multi_sql_result"}
            or bool(metadata.get("multi_task") and metadata.get("success_count", 0) > 0)
        )
        if not has_sql_result:
            return False, "expected_sql_plan_missing"
        actual_tables = set(plan.get("tables") or metadata.get("tables") or [])
        if expected_tables and not expected_tables.issubset(actual_tables):
            return False, f"expected_tables_missing:{sorted(expected_tables - actual_tables)}"
        return True, "sql_plan_match"

    if expected_route and actual_route == expected_route:
        return True, "route_match"

    if expected_tool == "answer" and result.get("response_mode") in {"answer", "chat_qa"}:
        return True, "answer_tool_match"

    return False, f"route_mismatch:expected={expected_route},actual={actual_route}"


def run_single(case: dict, base_url: str, session_id: str, actor_key: str = "") -> dict:
    """POST a single question and return the raw response + timing."""
    url = f"{base_url}/api/ai/chat"
    payload = {
        "messages": [{"role": "user", "content": case["question"]}],
        "session_id": session_id,
    }
    headers = {"X-Forwarded-For": actor_key} if actor_key else None
    start = time.perf_counter()
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        body = resp.json() if resp.status_code == 200 else {}
        error = _body_error(body, resp.status_code)
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        body = {}
        error = str(e)

    meta = body.get("metadata", {})
    timings = meta.get("timings_ms", {})
    plan_summary = meta.get("plan_summary", {})

    return {
        "http_status": resp.status_code if "resp" in dir() else 0,
        "elapsed_ms": elapsed_ms,
        "response_mode": body.get("mode"),
        "response_intent": body.get("intent"),
        "error": error,
        "error_code": body.get("error_code") or body.get("code"),
        "error_detail": body.get("detail"),
        "content_excerpt": str(body.get("content") or body.get("message") or "")[:300],
        "metadata": meta,
        "timings": timings,
        "plan_summary": plan_summary,
        "row_count": meta.get("row_count"),
    }


def run_probe(cases: list, base_url: str, runs_per_case: int, warmup: int, actor_prefix: str = "") -> dict:
    """Run all cases and collect stats."""
    tz = timezone(timedelta(hours=8))
    results = []

    for case in cases:
        case_id = case["id"]
        print(f"  {case_id}: {case['question'][:60]}...", end="", flush=True)

        # Warmup
        actor_key = f"{actor_prefix}-{case_id}" if actor_prefix else ""

        for _ in range(warmup):
            run_single(case, base_url, f"warmup-{case_id}", actor_key=actor_key)

        # Actual runs
        latencies = []
        stage_runs = []
        last_result = None
        for r in range(runs_per_case):
            result = run_single(case, base_url, f"probe-{case_id}-{r}", actor_key=actor_key)
            latencies.append(result["elapsed_ms"])
            stage_runs.append(result["timings"])
            last_result = result

        # Stats
        stats = {
            "count": len(latencies),
            "min": round(min(latencies), 2),
            "max": round(max(latencies), 2),
            "mean": round(statistics.mean(latencies), 2),
            "median": round(statistics.median(latencies), 2),
            "p95": round(sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) > 1 else latencies[0], 2),
        }

        # Stage stats
        stage_names = ["route", "retrieval", "llm", "db", "synthesis"]
        stage_stats = {}
        for stage in stage_names:
            vals = [s.get(stage, 0.0) for s in stage_runs if s]
            if vals:
                stage_stats[stage] = {
                    "count": len(vals),
                    "min": round(min(vals), 2),
                    "max": round(max(vals), 2),
                    "mean": round(statistics.mean(vals), 2),
                    "median": round(statistics.median(vals), 2),
                }

        # Pass/fail
        band = case.get("latency_band_ms", [0, 5000])
        in_band = band[0] <= stats["median"] <= band[1]
        pass_no_error = not bool(last_result.get("error")) if last_result else False
        pass_route, route_reason = _route_check(case, last_result)
        pass_case = bool(in_band and pass_no_error and pass_route)

        entry = {
            "id": case_id,
            "tier": case.get("tier", 0),
            "question": case["question"],
            "note": case.get("note", ""),
            "expected_route": case.get("expected_route"),
            "expected_tool": case.get("expected_tool"),
            "expected_tables": case.get("expected_tables", []),
            "latency_band_ms": band,
            "actual_route_intent": last_result.get("response_intent") if last_result else None,
            "actual_route": _actual_route(last_result),
            "actual_mode": last_result.get("response_mode") if last_result else None,
            "actual_error": last_result.get("error") if last_result else None,
            "actual_error_code": last_result.get("error_code") if last_result else None,
            "actual_error_detail": last_result.get("error_detail") if last_result else None,
            "content_excerpt": last_result.get("content_excerpt") if last_result else "",
            "metadata": last_result.get("metadata") if last_result else {},
            "latencies_ms": latencies,
            "stats": stats,
            "stage_runs": stage_runs,
            "stage_stats": stage_stats,
            "pass_latency": in_band,
            "pass_no_error": pass_no_error,
            "pass_route": pass_route,
            "route_reason": route_reason,
            "pass_case": pass_case,
        }
        results.append(entry)

        status = "PASS" if pass_case else "FAIL"
        print(f" {stats['median']}ms [{status}]")

    return results


def main():
    parser = argparse.ArgumentParser(description="AI Speed Probe Runner")
    parser.add_argument("--runs", type=int, default=1, help="Runs per case")
    parser.add_argument("--warmup", type=int, default=0, help="Warmup runs")
    parser.add_argument("--base-url", default=_DEFAULT_BASE, help="Backend URL")
    parser.add_argument("--tiers", type=str, default="", help="Comma-separated tier numbers to run")
    parser.add_argument("--actor-prefix", type=str, default="", help="Optional X-Forwarded-For prefix to isolate probe cases from per-IP rate limits")
    args = parser.parse_args()

    cases = load_cases()
    if args.tiers:
        tiers = [int(t.strip()) for t in args.tiers.split(",")]
        cases = [c for c in cases if c.get("tier") in tiers]

    print(f"Running {len(cases)} cases ({args.runs} runs each, {args.warmup} warmup)")
    print(f"Base URL: {args.base_url}")
    print()

    results = run_probe(cases, args.base_url, args.runs, args.warmup, actor_prefix=args.actor_prefix)

    # Overall stats
    all_latencies = [r["stats"]["median"] for r in results]
    overall = {
        "count": len(results),
        "min": round(min(all_latencies), 2),
        "max": round(max(all_latencies), 2),
        "mean": round(statistics.mean(all_latencies), 2),
        "median": round(statistics.median(all_latencies), 2),
        "p95": round(sorted(all_latencies)[int(len(all_latencies) * 0.95)], 2),
    }

    # Per-tier stats
    tiers = {}
    for r in results:
        t = f"tier_{r['tier']}"
        tiers.setdefault(t, []).append(r["stats"]["median"])
    tier_stats = {}
    for t, vals in sorted(tiers.items()):
        tier_stats[t] = {
            "count": len(vals),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2),
            "mean": round(statistics.mean(vals), 2),
            "median": round(statistics.median(vals), 2),
        }

    # Pass rate
    pass_count = sum(1 for r in results if r.get("pass_case"))
    pass_rate = round(pass_count / len(results) * 100, 1) if results else 0

    tz = timezone(timedelta(hours=8))
    output = {
        "generated_at": datetime.now(tz).isoformat(),
        "case_count": len(results),
        "runs_per_case": args.runs,
        "warmup_runs": args.warmup,
        "actor_prefix": args.actor_prefix,
        "pass_rate_pct": pass_rate,
        "pass_count": pass_count,
        "fail_count": len(results) - pass_count,
        "overall": overall,
        "tiers": tier_stats,
        "results": results,
    }

    out_path = Path(__file__).resolve().parent / "ai_speed_probe_results_v2.json"
    out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nResults written to {out_path}")
    print(f"Pass rate: {pass_rate}% ({pass_count}/{len(results)})")


if __name__ == "__main__":
    main()
