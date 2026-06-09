from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.prototypes.llm_tool_planner_eval import (  # noqa: E402
    ToolImpactAblationRunner,
    _load_cases,
    _select_configs,
    heuristic_llm_adapter,
    live_llm_adapter,
    score_plan,
)
from scripts.prototypes.plan_implement.models import ImplementationRequest  # noqa: E402
from scripts.prototypes.plan_implement.plan_implementer import PlanImplementer  # noqa: E402
from services.sql_builder import SqlBuilder  # noqa: E402


DEFAULT_CASES_PATH = ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_v13.json"
DEFAULT_CASES_PATH_V13_5 = ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_v13_5.json"
DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL = (
    ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_plan_generate_adversarial.json"
)


def _cases_path(case_set: str, explicit: Path | None) -> Path:
    if explicit:
        return explicit
    if case_set == "v13_5":
        return DEFAULT_CASES_PATH_V13_5
    if case_set == "plan_generate_adversarial":
        return DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL
    return DEFAULT_CASES_PATH


def _run_planner(cases: list[dict[str, Any]], configs, *, adapter: str, workers: int) -> dict[str, Any]:
    llm_adapter = live_llm_adapter if adapter == "live" else heuristic_llm_adapter
    runner = ToolImpactAblationRunner(llm_adapter=llm_adapter)
    return runner.run_cases(cases, configs, repair_mode="off", workers=workers)


def _load_from_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _trusted_filters(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in list((evidence.get("trusted_slots") or {}).get("filters") or []) if isinstance(item, dict)]


def _sql_compile_errors(plan: dict[str, Any]) -> list[dict[str, Any]]:
    if plan.get("tool") != "sql_query" or not plan.get("tables"):
        return []
    try:
        SqlBuilder().build(plan)
    except Exception as exc:
        return [{"code": "sql_compile_failure", "path": ["sql"], "message": str(exc)[:300]}]
    return []


def _implement_case(case: dict[str, Any], config_names: list[str], expected_case: dict[str, Any] | None = None) -> dict[str, Any]:
    scoring_case = expected_case or case
    implementer = PlanImplementer()
    output = {"id": case.get("id"), "layer": case.get("layer"), "question": case.get("question")}
    for name in config_names:
        payload = case.get(name) or {}
        plan_generate = payload.get("plan_generate_result") or {}
        evidence = plan_generate.get("evidence") or {}
        planner_metadata = plan_generate.get("metadata") or {}
        raw_plan = plan_generate.get("guarded_plan") or (payload.get("first_pass") or {}).get("plan") or {}
        extractable_plan = bool(planner_metadata.get("extractable_plan", bool(plan_generate.get("raw_plan"))))
        adapter_error = planner_metadata.get("adapter_error") or payload.get("adapter_error")
        planner_failed = bool(planner_metadata.get("planner_failed", payload.get("planner_failed", False)))
        llm_raw = payload.get("llm_raw") or ((payload.get("first_pass") or {}).get("llm_raw") or {})
        trusted = _trusted_filters(evidence)
        request = ImplementationRequest.from_plan(raw_plan, evidence=evidence)
        implemented = implementer.implement(request)
        compile_errors = _sql_compile_errors(implemented.implemented_plan)
        contract_errors = list(implemented.contract_errors) + compile_errors
        raw_score = score_plan(scoring_case, raw_plan, trusted_filters=trusted)
        implemented_score = score_plan(scoring_case, implemented.implemented_plan, trusted_filters=trusted)
        recovery_source = _recovery_source(raw_plan, request, evidence, extractable_plan)
        output[name] = {
            "raw_plan": raw_plan,
            "implemented_plan": implemented.implemented_plan,
            "tool_chain_trace": implemented.trace.to_dict(),
            "contract_errors": contract_errors,
            "raw_plan_score": raw_score,
            "implemented_plan_score": implemented_score,
            "implementation_delta": round(implemented_score["total"] - raw_score["total"], 4),
            "llm_raw": llm_raw,
            "adapter_error": adapter_error,
            "extractable_plan": extractable_plan,
            "raw_plan_empty": not extractable_plan,
            "planner_failed": planner_failed,
            "recovery_source": recovery_source,
        }
    return output


def _recovery_source(
    raw_plan: dict[str, Any],
    request: ImplementationRequest,
    evidence: dict[str, Any],
    extractable_plan: bool,
) -> str:
    if not extractable_plan or not raw_plan:
        return "evidence_only"
    request_plan = request.to_plan()
    for key in ("tool", "task_type", "tables", "select", "group_by", "aggregations", "order_by"):
        if not raw_plan.get(key) and request_plan.get(key):
            return "mixed"
    trusted_filters = _trusted_filters(evidence)
    if trusted_filters and not all(_contains_filter(list(raw_plan.get("filters") or []), expected) for expected in trusted_filters):
        return "mixed"
    return "raw_plan"


def _contains_filter(filters: list[dict[str, Any]], expected: dict[str, Any]) -> bool:
    for actual in filters:
        if not isinstance(actual, dict):
            continue
        if expected.get("column") and actual.get("column") != expected.get("column"):
            continue
        if expected.get("operator") and str(actual.get("operator", "=")).upper() != str(expected.get("operator", "=")).upper():
            continue
        if "value" in expected and str(actual.get("value")).lower() != str(expected.get("value")).lower():
            continue
        return True
    return False


def _implement_all(planner_result: dict[str, Any], *, workers: int, expected_cases: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cases = list(planner_result.get("cases") or [])
    config_names = list((planner_result.get("configs") or {}).keys())
    expected_by_id = {case.get("id"): case for case in list(expected_cases or [])}
    output_cases: list[dict[str, Any]] = [{} for _ in cases]
    if workers <= 1:
        for index, case in enumerate(cases):
            output_cases[index] = _implement_case(case, config_names, expected_by_id.get(case.get("id")))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_implement_case, case, config_names, expected_by_id.get(case.get("id"))): index
                for index, case in enumerate(cases)
            }
            for future in as_completed(futures):
                output_cases[futures[future]] = future.result()
    return _summarize(planner_result, output_cases, config_names)


def _summarize(planner_result: dict[str, Any], cases: list[dict[str, Any]], config_names: list[str]) -> dict[str, Any]:
    configs: dict[str, Any] = {}
    for name in config_names:
        raw_scores = []
        implemented_scores = []
        deltas = []
        raw_error_cases = 0
        implemented_error_cases = 0
        llm_error_cases = 0
        extractable_cases = 0
        planner_failed_cases = 0
        evidence_only_recovery_cases = 0
        implemented_success_cases = 0
        error_counts: dict[str, int] = {}
        adapter_error_counts: dict[str, int] = {}
        for index, case in enumerate(cases):
            payload = case.get(name) or {}
            raw = float((payload.get("raw_plan_score") or {}).get("total") or 0.0)
            implemented = float((payload.get("implemented_plan_score") or {}).get("total") or 0.0)
            raw_scores.append(raw)
            implemented_scores.append(implemented)
            deltas.append(implemented - raw)
            adapter_error = payload.get("adapter_error")
            if adapter_error:
                llm_error_cases += 1
                code = str(adapter_error)
                adapter_error_counts[code] = adapter_error_counts.get(code, 0) + 1
            if payload.get("extractable_plan"):
                extractable_cases += 1
            if payload.get("planner_failed"):
                planner_failed_cases += 1
            raw_errors = (((planner_result.get("cases") or [])[index].get(name) or {}).get("first_pass") or {}).get("contract_errors") or []
            if raw_errors:
                raw_error_cases += 1
            errors = list(payload.get("contract_errors") or [])
            if errors:
                implemented_error_cases += 1
            else:
                implemented_success_cases += 1
            if (
                payload.get("recovery_source") == "evidence_only"
                and not errors
                and implemented > raw
            ):
                evidence_only_recovery_cases += 1
            for error in errors:
                code = str(error.get("code") or "unknown_error")
                error_counts[code] = error_counts.get(code, 0) + 1
        count = max(len(cases), 1)
        configs[name] = {
            "raw_plan_score_mean": _mean(raw_scores),
            "implemented_plan_score_mean": _mean(implemented_scores),
            "implementation_delta_mean": round(_mean(implemented_scores) - _mean(raw_scores), 4),
            "implementation_delta_std": _std(deltas),
            "raw_hard_error_rate": round(raw_error_cases / count, 4),
            "implemented_hard_error_rate": round(implemented_error_cases / count, 4),
            "hard_error_delta": round((implemented_error_cases - raw_error_cases) / count, 4),
            "llm_error_rate": round(llm_error_cases / count, 4),
            "planner_extract_success_rate": round(extractable_cases / count, 4),
            "planner_failure_rate": round(planner_failed_cases / count, 4),
            "evidence_only_recovery_rate": round(evidence_only_recovery_cases / count, 4),
            "implemented_success_rate": round(implemented_success_cases / count, 4),
            "error_counts": dict(sorted(error_counts.items(), key=lambda item: (-item[1], item[0]))),
            "adapter_error_counts": dict(sorted(adapter_error_counts.items(), key=lambda item: (-item[1], item[0]))),
        }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "case_set": planner_result.get("case_set"),
        "case_count": len(cases),
        "configs": configs,
        "cases": cases,
    }


def _mean(values: list[float]) -> float:
    return round(statistics.mean(values), 4) if values else 0.0


def _std(values: list[float]) -> float:
    return round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0


def _write_report(result: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = out_path.with_suffix(".md")
    lines = [
        "# Plan Implement Prototype Eval",
        "",
        f"- generated_at: {result.get('generated_at')}",
        f"- case_set: {result.get('case_set')}",
        f"- case_count: {result.get('case_count')}",
        "",
    ]
    warnings = list(result.get("warnings") or [])
    if warnings:
        lines.append("## Warnings")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")
    lines.append("## Config Scores")
    for name, stats in (result.get("configs") or {}).items():
        lines.append(
            f"- {name}: raw={stats.get('raw_plan_score_mean')} "
            f"implemented={stats.get('implemented_plan_score_mean')} "
            f"delta={stats.get('implementation_delta_mean')} "
            f"raw_error_rate={stats.get('raw_hard_error_rate')} "
            f"implemented_error_rate={stats.get('implemented_hard_error_rate')} "
            f"llm_error_rate={stats.get('llm_error_rate')} "
            f"planner_extract_success_rate={stats.get('planner_extract_success_rate')} "
            f"evidence_only_recovery_rate={stats.get('evidence_only_recovery_rate')}"
        )
        for code, count in list((stats.get("adapter_error_counts") or {}).items())[:8]:
            lines.append(f"  - adapter_error[{code}]: {count}")
        for code, count in list((stats.get("error_counts") or {}).items())[:8]:
            lines.append(f"  - {code}: {count}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _warnings_for_result(result: dict[str, Any]) -> list[str]:
    if result.get("adapter") != "live":
        return []
    warnings: list[str] = []
    for name, stats in (result.get("configs") or {}).items():
        if float(stats.get("llm_error_rate") or 0.0) > 0:
            errors = stats.get("adapter_error_counts") or {}
            warnings.append(f"{name}: live adapter returned errors: {errors}")
        if float(stats.get("planner_extract_success_rate") or 0.0) == 0.0:
            warnings.append(f"{name}: live adapter produced no extractable plans")
    return warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prototype plan implementation tool-chain evaluation")
    parser.add_argument("--case-set", default="v13_focus60", choices=["v13_focus60", "v13_5", "plan_generate_adversarial"])
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--configs", default="semantic_ir_plus_slots,resolve_intent_full")
    parser.add_argument("--adapter", default="live", choices=["heuristic", "live", "from-json"])
    parser.add_argument("--from-json", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    ns = parser.parse_args(argv)

    start = time.perf_counter()
    if ns.adapter == "from-json":
        if not ns.from_json:
            raise SystemExit("--adapter from-json requires --from-json")
        planner_result = _load_from_json(ns.from_json)
        expected_cases = None
    else:
        cases = _load_cases(ns.case_set, _cases_path(ns.case_set, ns.cases))
        if ns.limit:
            cases = cases[: ns.limit]
        expected_cases = list(cases)
        configs = _select_configs(ns.configs)
        planner_result = _run_planner(cases, configs, adapter=ns.adapter, workers=ns.workers)
        planner_result.update({
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "case_set": ns.case_set,
            "case_count": len(cases),
            "adapter": ns.adapter,
            "configs_requested": ns.configs,
            "workers": ns.workers,
        })
    result = _implement_all(planner_result, workers=ns.workers, expected_cases=expected_cases)
    result["elapsed_seconds"] = round(time.perf_counter() - start, 2)
    result["adapter"] = ns.adapter
    result["configs_requested"] = ns.configs
    result["warnings"] = _warnings_for_result(result)

    if ns.no_write:
        print(json.dumps({
            "case_set": result.get("case_set"),
            "case_count": result.get("case_count"),
            "configs": result.get("configs"),
            "warnings": result.get("warnings"),
            "elapsed_seconds": result.get("elapsed_seconds"),
        }, indent=2, ensure_ascii=False))
    else:
        out = ns.out or Path(tempfile.gettempdir()) / f"plan_implement_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        _write_report(result, out)
        print(f"Saved {out}")
        print(f"Saved {out.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
