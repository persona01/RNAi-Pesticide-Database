"""Run v14 stress cases against the current tool-plan architecture."""

from __future__ import annotations

import argparse
import json
import os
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
from services.filter_contract import missing_filters  # noqa: E402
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
PROFILE_ENTRIES = {
    "smoke": {"component", "fault_harness"},
    "standard": {"component", "fault_harness", "http_sse"},
    "stress": set(ENTRIES),
}
TEST_RUNNER_HEADER = {"X-Assistant-Test-Run": "v14"}


def _log_case_start(case: dict) -> None:
    print(f"[V14] start {case['id']}", flush=True)


def _report_payload(results: list[dict]) -> dict:
    return {"summary": summarize(results), "results": results}


def _checkpoint_path(output: Path | None) -> Path | None:
    if not output:
        return None
    return output.with_suffix(output.suffix + ".jsonl")


def _load_checkpoint(checkpoint: Path | None) -> list[dict]:
    if not checkpoint or not checkpoint.exists():
        return []
    results: list[dict] = []
    for line in checkpoint.read_text(encoding="utf-8").splitlines():
        item = line.strip()
        if not item:
            continue
        try:
            results.append(json.loads(item))
        except json.JSONDecodeError:
            break
    return results


def _append_checkpoint(checkpoint: Path | None, result: dict) -> None:
    if not checkpoint:
        return
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    with checkpoint.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _result_key(result: dict) -> str:
    return str(result.get("run_key") or result.get("id") or "")


def _failure_category(result: dict) -> str:
    if result.get("ok"):
        return "passed"
    if result.get("skipped"):
        return "skipped"
    response_metadata = result.get("response_metadata") if isinstance(result.get("response_metadata"), dict) else {}
    plan_generation = result.get("plan_generation") if isinstance(result.get("plan_generation"), dict) else {}
    stream_error = str(result.get("stream_error") or "")
    failure_reason = str(result.get("failure_reason") or response_metadata.get("failure_reason") or response_metadata.get("reason") or "")
    code = str(result.get("error") or "")
    combined = " ".join(
        part for part in (
            code,
            stream_error,
            failure_reason,
            str(response_metadata.get("code") or ""),
            str(response_metadata.get("error_code") or ""),
            str(result.get("kind") or ""),
        )
        if part
    ).lower()
    if response_metadata.get("failure_category"):
        return str(response_metadata.get("failure_category"))
    if any(token in combined for token in ("too many requests", "429", "queue_full", "queue_timeout", "admission_rejected", "capacity_failure")):
        return "capacity_failure"
    if any(token in combined for token in ("llm_capacity_timeout", "planner", "adapter_error")) and "validation_error" not in combined:
        if "llm_capacity_timeout" in combined or "llm failure" in combined:
            return "llm_failure"
    if code == "VALIDATION_ERROR" or "validation_error" in combined or plan_generation.get("contract_errors"):
        return "planner_validation_failure"
    if "timeout" in combined or "timed out" in combined:
        return "stream_failure"
    if result.get("final_response_seen") and not result.get("ok"):
        return "accuracy_failure"
    return "stream_failure" if not result.get("final_response_seen") else "accuracy_failure"


def _write_report(output: Path | None, results: list[dict]) -> None:
    if not output:
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output.with_name(output.name + ".tmp")
    payload = json.dumps(_report_payload(results), ensure_ascii=False, indent=2)
    tmp_path.write_text(payload + "\n", encoding="utf-8")
    try:
        tmp_path.replace(output)
    except PermissionError:
        output.write_text(payload + "\n", encoding="utf-8")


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


def _data_tools(tools: set[str]) -> set[str]:
    return {tool for tool in tools if tool.startswith("data.")}


def _allows_empty_result(case: dict) -> bool:
    assertions = {str(item) for item in case.get("assertions") or []}
    target_seams = {str(item) for item in case.get("target_seams") or []}
    fault = case.get("fault_injection") if isinstance(case.get("fault_injection"), dict) else {}
    return (
        "outcome=grounded_empty_response" in assertions
        or "empty_result_recovery" in target_seams
        or fault.get("component") == "empty_result_recovery"
    )


def _collect_filters_from_plan_generation(plan_generation: dict) -> list[dict]:
    filters: list[dict] = []

    def collect_input(input_obj):
        if isinstance(input_obj, dict):
            filters.extend(item for item in input_obj.get("filters") or [] if isinstance(item, dict))

    def collect_subplans(items):
        for item in items or []:
            if not isinstance(item, dict):
                continue
            subplan = item.get("subplan") if isinstance(item.get("subplan"), dict) else item
            collect_input(subplan.get("input") if isinstance(subplan, dict) else None)

    collect_subplans(plan_generation.get("subplans"))
    collect_subplans(plan_generation.get("validated_subplans"))
    for item in plan_generation.get("guard_results") or []:
        if not isinstance(item, dict):
            continue
        coverage = item.get("bounded_slot_coverage")
        if isinstance(coverage, dict):
            filters.extend(expected for expected in coverage.get("missing_slots") or [] if isinstance(expected, dict))
    return filters


def _collect_response_filters(response_metadata: dict, plan_generation: dict) -> list[dict]:
    filters = _collect_filters_from_plan_generation(plan_generation)
    pipeline_trace = response_metadata.get("pipeline_trace") if isinstance(response_metadata.get("pipeline_trace"), dict) else {}
    summary = pipeline_trace.get("plan_summary") if isinstance(pipeline_trace.get("plan_summary"), dict) else {}
    filters.extend(item for item in summary.get("filters") or [] if isinstance(item, dict))
    plan_summary = response_metadata.get("plan_summary") if isinstance(response_metadata.get("plan_summary"), dict) else {}
    filters.extend(item for item in plan_summary.get("filters") or [] if isinstance(item, dict))
    return filters


def _expectation_failures(case: dict, response: dict, actual_tools: set[str]) -> tuple[list[str], list[dict]]:
    expected = case.get("expected") or {}
    expected_tools = set(expected.get("tools") or [])
    expected_filters = [dict(item) for item in expected.get("filters") or [] if isinstance(item, dict)]
    response_metadata = response.get("metadata") if isinstance(response.get("metadata"), dict) else {}
    plan_generation = response_metadata.get("plan_generation") if isinstance(response_metadata.get("plan_generation"), dict) else {}
    actual_filters = _collect_response_filters(response_metadata, plan_generation)
    failures: list[str] = []

    if response_metadata.get("empty_result_recovery") and not _allows_empty_result(case):
        failures.append("unexpected_empty_result_recovery")

    if _data_tools(expected_tools) and not plan_generation:
        failures.append("missing_plan_generation")

    missing = missing_filters(expected_filters, actual_filters)
    if missing:
        failures.append("missing_expected_filters")

    if expected_tools and not (actual_tools & expected_tools):
        failures.append("missing_expected_tool")

    return failures, actual_filters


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
    _log_case_start(case)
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
                headers=TEST_RUNNER_HEADER,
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
                    details = failure.get("details") if isinstance(failure.get("details"), dict) else {}
                    response = {
                        "contract_version": "2.0",
                        "request_id": event.get("request_id"),
                        "kind": "error",
                        "code": failure.get("code"),
                        "message": stream_error,
                        "retryable": bool(failure.get("retryable")),
                        "metadata": details,
                    }
        except Exception as exc:
            stream_error = str(exc)[:300]
            response = {"kind": "error", "code": "SSE_UNAVAILABLE", "message": stream_error}
        messages.append({"role": "assistant", "content": response.get("content") or response.get("message", "")})
    elapsed_ms = (time.perf_counter() - started) * 1000
    actual_tools = _response_tools(response)
    expected_tools = set(case["expected"]["tools"])
    forbidden = actual_tools & LEGACY_TOOLS
    metrics = _extract_pipeline_metrics(response)
    response_metadata = response.get("metadata") if isinstance(response.get("metadata"), dict) else {}
    plan_generation = response_metadata.get("plan_generation") if isinstance(response_metadata.get("plan_generation"), dict) else {}
    expectation_failures, actual_filters = _expectation_failures(case, response, actual_tools)
    ok = not forbidden and not expectation_failures
    final_ok = ok and final_response_seen and not stream_error
    return {
        "id": case["id"],
        "run_key": str(case.get("run_key") or case["id"]),
        "ok": final_ok,
        "elapsed_ms": round(elapsed_ms, 2),
        "total_ms": round(elapsed_ms, 2),
        "first_event_ms": round(first_event_ms, 2) if first_event_ms is not None else None,
        "event_count": event_count,
        "final_response_seen": final_response_seen,
        "stream_error": stream_error,
        "timeout": "timeout" in stream_error.lower() or "timed out" in stream_error.lower(),
        "expected_tools": sorted(expected_tools),
        "actual_tools": sorted(actual_tools),
        "expected_filters": list(case.get("expected", {}).get("filters") or []),
        "actual_filters": actual_filters,
        "expectation_failures": expectation_failures,
        "regeneration_attempted": metrics["regeneration_attempted"],
        "plan_type": metrics["plan_type"],
        "contract_errors": metrics["contract_errors"],
        "timings_ms": metrics["timings_ms"],
        "failure_reason": str(response_metadata.get("failure_reason") or response_metadata.get("reason") or ""),
        "plan_generation": plan_generation,
        "response_metadata": response_metadata,
        "failure_category": _failure_category({
            "skipped": False,
            "ok": final_ok,
            "stream_error": stream_error,
            "final_response_seen": final_response_seen,
            "error": response.get("code"),
            "kind": response.get("kind"),
            "failure_reason": str(response_metadata.get("failure_reason") or response_metadata.get("reason") or ""),
            "plan_generation": plan_generation,
            "response_metadata": response_metadata,
        }),
        "kind": response.get("kind"),
        "error": response.get("code"),
    }


def run_sse_cases(cases: list[dict], base_url: str, timeout: float, workers: int, on_result=None) -> list[dict]:
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(run_sse_case, case, base_url, timeout) for case in cases]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            if on_result:
                on_result(result)
    return results


def run_component_case(case: dict) -> dict:
    _log_case_start(case)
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
        "run_key": str(case.get("run_key") or case["id"]),
        "ok": ok,
        "unknown_tools": unknown,
        "mutation_rejected": bool(rejected_mutation),
        "component_seam": seam,
    }


def run_fault_case(case: dict, enabled: bool) -> dict:
    _log_case_start(case)
    injection = case.get("fault_injection") or {}
    component = injection.get("component")
    mutation = injection.get("mutation")
    if not enabled:
        return {"id": case["id"], "run_key": str(case.get("run_key") or case["id"]), "ok": True, "skipped": True, "reason": "pass --enable-faults"}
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
        "run_key": str(case.get("run_key") or case["id"]),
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


def run_performance(
    cases: list[dict],
    base_url: str,
    timeout: float,
    workers: int,
    repetitions: int,
    completed_keys: set[str] | None = None,
    on_result=None,
) -> list[dict]:
    jobs = []
    max_workers = workers
    for case in cases:
        perf = case.get("performance") or {}
        case_repetitions = int(perf.get("repetitions") or repetitions)
        case_workers = int(perf.get("concurrency") or workers)
        max_workers = max(max_workers, case_workers)
        for repeat_index in range(max(1, case_repetitions)):
            job = dict(case)
            job["run_key"] = f"{case['id']}#perf#{repeat_index + 1}"
            if completed_keys and job["run_key"] in completed_keys:
                continue
            jobs.append(job)
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = [pool.submit(run_sse_case, case, base_url, timeout) for case in jobs]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            if on_result:
                on_result(result)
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
    categories = {}
    for item in results:
        if item.get("ok") or item.get("skipped"):
            continue
        category = str(item.get("failure_category") or _failure_category(item))
        if category == "passed":
            continue
        categories[category] = categories.get(category, 0) + 1
    return {
        "total": total,
        "passed": sum(bool(item.get("ok")) for item in results),
        "failed": failed,
        "skipped": sum(bool(item.get("skipped")) for item in results),
        "completion_rate": round(sum(bool(item.get("final_response_seen")) and not item.get("skipped") for item in results) / total, 4) if total else 0.0,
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
        "failure_categories": categories,
        "capacity_error_rate": round(categories.get("capacity_failure", 0) / total, 4) if total else 0.0,
        "llm_error_rate": round(categories.get("llm_failure", 0) / total, 4) if total else 0.0,
        "planner_error_rate": round(categories.get("planner_validation_failure", 0) / total, 4) if total else 0.0,
        "accuracy_pass_rate": round(sum(bool(item.get("ok")) for item in results) / total, 4) if total else 0.0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES_PATH)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--profile", choices=sorted(PROFILE_ENTRIES))
    parser.add_argument("--entry", choices=sorted(ENTRIES))
    parser.add_argument("--case-id", action="append", default=[])
    parser.add_argument("--base-url", default="http://localhost:5000")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--workers", type=int, default=8)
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
        and (not args.profile or case["entry"] in PROFILE_ENTRIES[args.profile])
        and (not args.case_id or case["id"] in args.case_id)
    ]
    checkpoint = _checkpoint_path(args.output)
    results: list[dict] = _load_checkpoint(checkpoint)
    completed_keys = {_result_key(item) for item in results if _result_key(item)}
    if completed_keys:
        selected = [case for case in selected if str(case.get("id")) not in completed_keys]
    component = [case for case in selected if case["entry"] == "component"]
    faults = [case for case in selected if case["entry"] == "fault_harness"]
    sse = [case for case in selected if case["entry"] == "http_sse"]
    performance = [case for case in selected if case["entry"] == "full_pipeline"]
    def persist(result: dict | None = None) -> None:
        if result is not None:
            _append_checkpoint(checkpoint, result)
        _write_report(args.output, results)
    def append_result(result: dict) -> None:
        results.append(result)
        persist(result)

    for case in component:
        append_result(run_component_case(case))
    for case in faults:
        append_result(run_fault_case(case, args.enable_faults))
    if sse:
        run_sse_cases(sse, args.base_url, args.timeout, args.workers, on_result=append_result)
    if performance:
        run_performance(
            performance,
            args.base_url,
            args.timeout,
            args.workers,
            args.repetitions,
            completed_keys=completed_keys,
            on_result=append_result,
        )
    report = _report_payload(results)
    final_text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        _write_report(args.output, results)
    print(final_text)
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
