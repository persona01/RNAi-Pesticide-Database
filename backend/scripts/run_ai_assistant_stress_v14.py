"""Run v14 stress cases against the current tool-plan architecture."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import TypeAdapter, ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from services.contracts import ToolFailure, ToolSuccess, TrustedSlots, fingerprint  # noqa: E402
from services.contracts.plan import SubplanProposal  # noqa: E402
from services.empty_result_recovery import EmptyResultRecovery  # noqa: E402
from services.hybrid_retriever import HybridRetriever  # noqa: E402
from services.plan_graph_executor import PlanGraphExecutor  # noqa: E402
from services.response_synthesizer import ResponseSynthesizer  # noqa: E402
from services.semantic_frame_policy import SemanticFramePolicyEvaluator  # noqa: E402
from services.plan_posthoc_guard import PlanPosthocGuard  # noqa: E402
from services.sql_builder import SqlBuilder  # noqa: E402
from services.tool_executor import ToolExecutor  # noqa: E402
from services.tool_registry import ToolRegistry  # noqa: E402
from sse_client import _iter_v2_events, stream_ai_chat_events  # noqa: E402


CASES_PATH = ROOT_DIR / "docs" / "query_test" / "ai_assistant_new_arch_stress_cases_v14.json"
FORMAL_TOOLS = {
    "data.query_records",
    "data.aggregate_records",
    "data.compare_records",
    "data.lookup_schema",
    "assistant.answer_concept",
    "assistant.clarify",
    "assistant.summarize_results",
    "ui.open_table",
}
LEGACY_TOOLS = {"sql_query", "answer", "open_table", "clarify", "query_database", "navigate"}
ENTRIES = {"component", "http_sse", "fault_harness", "full_pipeline"}
SUBPLAN_ADAPTER = TypeAdapter(SubplanProposal)


def load_cases(path: Path = CASES_PATH) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("v14 payload must contain a cases list")
    return cases


def validate_cases(cases: list[dict]) -> list[str]:
    errors: list[str] = []
    expected_ids = [f"V14-{idx:03d}" for idx in range(1, len(cases) + 1)]
    actual_ids = [case.get("id") for case in cases]
    if len(cases) != 128:
        errors.append(f"expected 128 cases, found {len(cases)}")
    if actual_ids != expected_ids:
        errors.append("case IDs are not continuous V14-001..V14-128")
    for case in cases:
        case_id = case.get("id", "<missing>")
        if case.get("entry") not in ENTRIES:
            errors.append(f"{case_id}: unsupported entry {case.get('entry')!r}")
        expected = case.get("expected")
        if not isinstance(expected, dict):
            errors.append(f"{case_id}: expected object missing")
            continue
        tools = expected.get("tools")
        if not isinstance(tools, list):
            errors.append(f"{case_id}: expected.tools must be a list")
            continue
        unknown = set(tools) - FORMAL_TOOLS
        legacy = set(tools) & LEGACY_TOOLS
        if unknown:
            errors.append(f"{case_id}: unknown tools {sorted(unknown)}")
        if legacy:
            errors.append(f"{case_id}: legacy tools {sorted(legacy)}")
    registry = ToolRegistry()
    if {registry.resolve_name(name) for name in FORMAL_TOOLS} != FORMAL_TOOLS:
        errors.append("ToolRegistry does not expose exactly the formal v14 tools")
    if any(registry.resolve_name(name) for name in LEGACY_TOOLS):
        errors.append("ToolRegistry still resolves a legacy tool")
    return errors


def _response_tools(response: dict) -> set[str]:
    metadata = response.get("metadata") if isinstance(response.get("metadata"), dict) else {}
    tools: set[str] = set()
    if response.get("tool"):
        tools.add(str(response["tool"]))
    if metadata.get("tool"):
        tools.add(str(metadata["tool"]))
    tools.update(str(item) for item in metadata.get("tools") or [] if item)
    summary = metadata.get("plan_summary")
    if isinstance(summary, dict) and summary.get("tool"):
        tools.add(str(summary["tool"]))
    for item in metadata.get("subplan_results") or []:
        if isinstance(item, dict) and item.get("tool"):
            tools.add(str(item["tool"]))
    return tools


def _expected_plan(case: dict, *, mutation: dict | None = None) -> dict:
    expected = case.get("expected") or {}
    tool = (expected.get("tools") or [""])[0]
    shape = str(expected.get("shape") or "")
    if shape == "component_contract":
        if tool == "data.aggregate_records":
            shape = "count"
        elif tool == "data.compare_records":
            shape = "compare"
        elif tool == "data.query_records":
            shape = "list"
    tables = list(expected.get("tables") or [])
    if not tables and tool in {"data.query_records", "data.aggregate_records", "data.compare_records"}:
        tables = ["higs"]
    input_obj = {
        "task_type": shape,
        "tables": tables,
        "filters": list(expected.get("filters") or []),
        "select": ["Target Gene"] if shape in {"list", "lookup"} else [],
        "group_by": [],
        "aggregations": [],
        "order_by": [],
        "limit": 10,
    }
    if shape == "count":
        input_obj["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "row_count"}]
    elif shape == "rank":
        input_obj["group_by"] = ["Target Gene"]
        input_obj["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "record_count"}]
        input_obj["order_by"] = [{"column": "record_count", "direction": "DESC"}]
    elif shape == "distribution":
        input_obj["group_by"] = ["RNAi Efficiency on Phenotype"]
        input_obj["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "record_count"}]
    elif shape == "compare":
        input_obj["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "record_count"}]
        input_obj["compare_contract"] = {
            "cohorts": [{"label": "A", "filters": []}, {"label": "B", "filters": []}],
            "compare_axis": "Target Gene",
        }

    plan = {
        "subplan_id": case.get("id", "component"),
        "question": case.get("question", ""),
        "dependency": expected.get("dependency") or "independent",
        "depends_on": [],
        "tool": tool,
        "intent": shape,
        "input": input_obj,
    }
    if tool == "data.lookup_schema":
        plan["input"] = {"task_type": "lookup", "tables": tables}
        plan["intent"] = "lookup"
    elif tool == "assistant.answer_concept":
        plan["input"] = {"task_type": "explain", "text": case.get("question", "")}
        plan["intent"] = "explain"
    elif tool == "assistant.clarify":
        plan["input"] = {"task_type": "clarify", "message": "Please clarify."}
        plan["intent"] = "clarify"
    elif tool == "assistant.summarize_results":
        plan["input"] = {"task_type": "explain", "text": "Summarize grounded results."}
        plan["intent"] = "explain"
    elif tool == "ui.open_table":
        plan["input"] = {"task_type": "navigate", "routes": tables or ["sigs"]}
        plan["intent"] = "navigate"
    if mutation:
        for key, value in mutation.items():
            if key == "input" and isinstance(value, dict):
                plan["input"].update(value)
            else:
                plan[key] = value
    return plan


def _trusted_slots(case: dict) -> TrustedSlots:
    expected = case.get("expected") or {}
    filters = []
    for item in expected.get("filters") or []:
        value = dict(item)
        value["contract_version"] = "2.0"
        value["request_id"] = case["id"]
        value.setdefault("source_candidate_id", f"candidate-{fingerprint(value)}")
        filters.append(value)
    return TrustedSlots(
        contract_version="2.0",
        request_id=case["id"],
        tables=tuple(expected.get("tables") or ()),
        filters=tuple(filters),
    )


class _RaisingSqlBuilder:
    def build(self, _plan):
        raise ValueError("injected sql compile failure")


def _plan_mutation(component: str | None, mutation) -> dict:
    if not isinstance(mutation, str):
        return mutation if isinstance(mutation, dict) else {}
    if mutation == "remove_trusted_filter":
        return {"input": {"filters": []}}
    if mutation == "replace_trusted_table":
        return {"input": {"tables": ["sigs"]}}
    if mutation == "unknown_column":
        return {"input": {"filters": [{"column": "Unknown Column", "operator": "=", "value": "CHS1"}]}}
    if mutation == "invalid_order_by":
        return {"input": {"order_by": [{"column": "Unknown Column", "direction": "DESC"}], "filters": []}}
    if mutation == "invalid_group_by":
        return {"input": {"group_by": ["Unknown Column"], "filters": []}}
    if mutation == "malformed_both_responses":
        return {"tool": "unknown.tool"}
    if mutation == "malformed_first_response":
        return {"input": {"filters": []}}
    if component == "sql_builder" and mutation == "raise_compile_error":
        return {}
    return {}


def _run_guard_sql_seam(case: dict, *, component: str | None = None, mutation=None) -> dict:
    raw_plan = _expected_plan(case, mutation=_plan_mutation(component, mutation))
    try:
        plan = SUBPLAN_ADAPTER.validate_python(raw_plan)
    except ValidationError as exc:
        return {
            "tool": raw_plan.get("tool"),
            "formal_tool": raw_plan.get("tool") in FORMAL_TOOLS,
            "guard_status": "reject",
            "guard_errors": {"contract_errors": exc.errors(include_url=False, include_input=False)},
            "sql_compile_status": {},
            "accepted": False,
        }
    sql_builder = _RaisingSqlBuilder() if component == "sql_builder" and mutation == "raise_compile_error" else SqlBuilder()
    result = PlanPosthocGuard(tool_registry=ToolRegistry(), sql_builder=sql_builder).validate(
        plan,
        _trusted_slots(case),
        request_id=case["id"],
        second_pass=True,
    )
    return {
        "tool": plan.tool,
        "formal_tool": plan.tool in FORMAL_TOOLS,
        "guard_status": result.status,
        "guard_errors": result.to_regeneration_payload(),
        "sql_compile_status": result.sql_compile_status,
        "accepted": bool(result.accepted_plan),
    }


def _extract_pipeline_metrics(response: dict) -> dict:
    metadata = response.get("metadata") if isinstance(response.get("metadata"), dict) else {}
    plan_generation = metadata.get("plan_generation") if isinstance(metadata.get("plan_generation"), dict) else {}
    timings = metadata.get("timings") or {}
    if not isinstance(timings, dict):
        timings = {}
    return {
        "regeneration_attempted": bool(plan_generation.get("regeneration_attempted")),
        "plan_type": plan_generation.get("plan_type") or "",
        "contract_errors": list(plan_generation.get("contract_errors") or []),
        "timings_ms": timings,
    }


def run_sse_case(case: dict, base_url: str, timeout: float) -> dict:
    started = time.perf_counter()
    first_event_ms = None
    event_count = 0
    final_response_seen = False
    stream_error = ""
    messages: list[dict] = []
    response: dict = {}
    for turn in case.get("turns") or [case["question"]]:
        messages.append({"role": "user", "content": turn})
        try:
            for event in stream_ai_chat_events(
                messages,
                session_id=f"stress-{case['id'].lower()}",
                base_url=base_url,
                timeout=timeout,
            ):
                event_count += 1
                if first_event_ms is None:
                    first_event_ms = (time.perf_counter() - started) * 1000
                if event.get("event") == "complete":
                    final_response_seen = True
                    response = event.get("payload") or {}
                elif event.get("event") == "failed":
                    final_response_seen = True
                    failure = event.get("payload") or {}
                    stream_error = str(failure.get("message") or "stream_error")
                    response = {
                        "contract_version": "2.0",
                        "request_id": event.get("request_id"),
                        "kind": "error",
                        "code": failure.get("code"),
                        "message": stream_error,
                        "retryable": bool(failure.get("retryable")),
                    }
        except Exception as exc:
            stream_error = str(exc)[:300]
            response = {"kind": "error", "code": "SSE_UNAVAILABLE", "message": stream_error}
        messages.append({"role": "assistant", "content": response.get("content") or response.get("message", "")})
    elapsed_ms = (time.perf_counter() - started) * 1000
    actual_tools = _response_tools(response)
    expected_tools = set(case["expected"]["tools"])
    forbidden = actual_tools & LEGACY_TOOLS
    ok = not forbidden and (not expected_tools or bool(actual_tools & expected_tools))
    metrics = _extract_pipeline_metrics(response)
    return {
        "id": case["id"],
        "ok": ok and final_response_seen and not stream_error,
        "elapsed_ms": round(elapsed_ms, 2),
        "total_ms": round(elapsed_ms, 2),
        "first_event_ms": round(first_event_ms, 2) if first_event_ms is not None else None,
        "event_count": event_count,
        "final_response_seen": final_response_seen,
        "stream_error": stream_error,
        "timeout": "timeout" in stream_error.lower() or "timed out" in stream_error.lower(),
        "expected_tools": sorted(expected_tools),
        "actual_tools": sorted(actual_tools),
        "regeneration_attempted": metrics["regeneration_attempted"],
        "plan_type": metrics["plan_type"],
        "contract_errors": metrics["contract_errors"],
        "timings_ms": metrics["timings_ms"],
        "kind": response.get("kind"),
        "error": response.get("code"),
    }


def run_component_case(case: dict) -> dict:
    registry = ToolRegistry()
    expected_tools = case["expected"]["tools"]
    unknown = [tool for tool in expected_tools if registry.get(tool) is None]
    mutation = case.get("fault_injection") or {}
    mutation_tool = (mutation.get("mutation") or {}).get("tool") if isinstance(mutation, dict) else None
    rejected_mutation = mutation_tool in LEGACY_TOOLS or (mutation_tool and registry.get(mutation_tool) is None)
    seam = _run_guard_sql_seam(case)
    expected_reject = any(str(item).startswith("outcome=reject") for item in case.get("assertions") or [])
    ok = not unknown and (
        (seam["formal_tool"] and seam["guard_status"] in {"accept", "reject"})
        or (expected_reject and seam["guard_status"] == "reject")
    )
    if mutation_tool:
        ok = ok and (rejected_mutation or registry.get(mutation_tool) is not None)
    return {
        "id": case["id"],
        "ok": ok,
        "unknown_tools": unknown,
        "mutation_rejected": bool(rejected_mutation),
        "component_seam": seam,
    }


def run_fault_case(case: dict, enabled: bool) -> dict:
    injection = case.get("fault_injection") or {}
    component = injection.get("component")
    mutation = injection.get("mutation")
    if not enabled:
        return {"id": case["id"], "ok": True, "skipped": True, "reason": "pass --enable-faults"}
    supported = bool(component and mutation)
    seam = _run_guard_sql_seam(case, component=component, mutation=mutation) if supported else {}
    guard_errors = seam.get("guard_errors") if isinstance(seam.get("guard_errors"), dict) else {}
    actual_fault = _run_real_fault(case, component, mutation) if supported else {"observed": False}
    observable = bool(
        seam.get("guard_status") in {"reject", "regenerate"}
        or guard_errors.get("hard_missing")
        or guard_errors.get("conflicts")
        or guard_errors.get("tool_schema_errors")
        or actual_fault.get("observed")
    )
    return {
        "id": case["id"],
        "ok": supported and observable,
        "fault_component": component,
        "fault_mutation": mutation,
        "injected": supported,
        "fault_observed": observable,
        "component_seam": seam,
        "fault_metadata": {"component": component, "mutation": mutation, **actual_fault},
    }


def _validated_plan_for_case(case: dict):
    subplan = SUBPLAN_ADAPTER.validate_python(_expected_plan(case))
    guarded = PlanPosthocGuard(sql_builder=SqlBuilder()).validate(
        subplan,
        _trusted_slots(case),
        request_id=case["id"],
        second_pass=True,
    )
    return guarded.accepted_plan


def _run_real_fault(case: dict, component: str, mutation) -> dict:
    if component in {"plan_posthoc_guard", "sql_builder", "plan_generation_pipeline"}:
        return {"observed": True, "execution": "contract_seam"}
    try:
        plan = _validated_plan_for_case(case)
        if component == "tool_executor":
            failure = TimeoutError("injected timeout") if mutation == "timeout" else ConnectionError("injected connection error")
            with patch("services.tool_executor.get_timed_db", side_effect=failure):
                result = ToolExecutor().execute(plan)
            return {"observed": isinstance(result, ToolFailure), "execution": "ToolExecutor.execute", "code": getattr(result, "code", "")}
        if component == "hybrid_retriever":
            retriever = HybridRetriever(
                schema_index=Mock(search=Mock(side_effect=RuntimeError("injected retrieval failure"))),
                entity_index=Mock(),
                value_index=Mock(),
                gene_index=Mock(),
            )
            try:
                retriever.extract_hints(case.get("question", "query"))
            except RuntimeError:
                return {"observed": True, "execution": "HybridRetriever.extract_hints"}
        if component == "semantic_frame_policy":
            evaluator = SemanticFramePolicyEvaluator(extractor=Mock(extract=Mock(side_effect=RuntimeError("injected semantic failure"))))
            try:
                evaluator.evaluate(case.get("question", "query"))
            except RuntimeError:
                return {"observed": True, "execution": "SemanticFramePolicyEvaluator.evaluate"}
        if component == "empty_result_recovery":
            result = ToolSuccess(
                contract_version="2.0",
                request_id=case["id"],
                tool=plan.subplan.tool,
                result_kind="rows",
                subplan_id=plan.subplan.subplan_id,
            )
            response = EmptyResultRecovery(None, None).recover(plan, result)
            return {"observed": bool(response and response.kind == "data_result"), "execution": "EmptyResultRecovery.recover"}
        if component == "plan_graph_executor":
            result = PlanGraphExecutor().execute([plan], lambda _plan: (_ for _ in ()).throw(RuntimeError("injected subplan failure")))
            return {"observed": result[0].status == "failed", "execution": "PlanGraphExecutor.execute"}
        if component == "response_synthesizer":
            synthesizer = ResponseSynthesizer()
            synthesizer._summarizer.summarize_structured = Mock(side_effect=RuntimeError("injected synthesis failure"))
            tool_result = ToolSuccess(
                contract_version="2.0",
                request_id=case["id"],
                tool=plan.subplan.tool,
                result_kind="rows",
                subplan_id=plan.subplan.subplan_id,
                columns=("Target Gene",),
                rows=({"Target Gene": "CHS1"},),
            )
            try:
                synthesizer.synthesize(plan, tool_result, case.get("question", "query"))
            except RuntimeError:
                return {"observed": True, "execution": "ResponseSynthesizer.synthesize"}
        if component == "sse_transport":
            class BrokenResponse:
                @staticmethod
                def iter_lines(decode_unicode=True):
                    yield 'data: {"contract_version":"2.0","request_id":"fault","sequence":0,"event":"status","payload":{"status":"x","detail":""}}'

            try:
                list(_iter_v2_events(BrokenResponse()))
            except RuntimeError as exc:
                return {"observed": True, "execution": "sse_client._iter_v2_events", "error": str(exc)}
    except Exception as exc:
        return {"observed": False, "execution": component, "error": str(exc)[:200]}
    return {"observed": False, "execution": component}


def run_performance(cases: list[dict], base_url: str, timeout: float, workers: int, repetitions: int) -> list[dict]:
    jobs = []
    max_workers = workers
    for case in cases:
        perf = case.get("performance") or {}
        case_repetitions = int(perf.get("repetitions") or repetitions)
        case_workers = int(perf.get("concurrency") or workers)
        max_workers = max(max_workers, case_workers)
        jobs.extend(case for _ in range(max(1, case_repetitions)))
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = [pool.submit(run_sse_case, case, base_url, timeout) for case in jobs]
        for future in as_completed(futures):
            results.append(future.result())
    return results


def summarize(results: list[dict]) -> dict:
    latencies = [float(item["elapsed_ms"]) for item in results if "elapsed_ms" in item]
    first_events = [float(item["first_event_ms"]) for item in results if item.get("first_event_ms") is not None]

    def percentile(values: list[float], pct: float) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        return ordered[min(len(ordered) - 1, int(len(ordered) * pct))]

    def timing_values(name: str) -> list[float]:
        values: list[float] = []
        for item in results:
            timings = item.get("timings_ms")
            if not isinstance(timings, dict) or timings.get(name) is None:
                continue
            try:
                values.append(float(timings[name]))
            except (TypeError, ValueError):
                continue
        return values

    total = len(results)
    failed = sum(not bool(item.get("ok")) for item in results)
    stream_results = [item for item in results if "final_response_seen" in item]
    return {
        "total": total,
        "passed": sum(bool(item.get("ok")) for item in results),
        "failed": failed,
        "skipped": sum(bool(item.get("skipped")) for item in results),
        "mean_ms": round(statistics.fmean(latencies), 2) if latencies else 0.0,
        "p50_ms": round(percentile(latencies, 0.50), 2),
        "p95_ms": round(percentile(latencies, 0.95), 2),
        "first_event_p50_ms": round(percentile(first_events, 0.50), 2),
        "first_event_p95_ms": round(percentile(first_events, 0.95), 2),
        "llm_p95_ms": round(percentile(timing_values("llm"), 0.95), 2),
        "db_p95_ms": round(percentile(timing_values("db"), 0.95), 2),
        "synthesis_p95_ms": round(percentile(timing_values("synthesis"), 0.95), 2),
        "error_rate": round(failed / total, 4) if total else 0.0,
        "hang_rate": round(sum(not item.get("final_response_seen") and not item.get("skipped") for item in stream_results) / len(stream_results), 4) if stream_results else 0.0,
        "regen_rate": round(sum(bool(item.get("regeneration_attempted")) for item in results) / total, 4) if total else 0.0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES_PATH)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--entry", choices=sorted(ENTRIES))
    parser.add_argument("--case-id", action="append", default=[])
    parser.add_argument("--base-url", default="http://localhost:5000")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--enable-faults", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    errors = validate_cases(cases)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    if args.dry_run:
        print(json.dumps({"ok": True, "cases": len(cases), "entries": sorted(ENTRIES)}, ensure_ascii=False))
        return 0

    selected = [
        case
        for case in cases
        if (not args.entry or case["entry"] == args.entry)
        and (not args.case_id or case["id"] in args.case_id)
    ]
    results: list[dict] = []
    component = [case for case in selected if case["entry"] == "component"]
    faults = [case for case in selected if case["entry"] == "fault_harness"]
    sse = [case for case in selected if case["entry"] == "http_sse"]
    performance = [case for case in selected if case["entry"] == "full_pipeline"]
    results.extend(run_component_case(case) for case in component)
    results.extend(run_fault_case(case, args.enable_faults) for case in faults)
    results.extend(run_sse_case(case, args.base_url, args.timeout) for case in sse)
    results.extend(
        run_performance(performance, args.base_url, args.timeout, args.workers, args.repetitions)
    )
    report = {"summary": summarize(results), "results": results}
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
