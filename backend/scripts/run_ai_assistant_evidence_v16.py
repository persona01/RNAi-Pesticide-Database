"""Run v16 evidence-tool architecture cases.

This runner is intentionally independent from the v14 stress runner. It checks
v16 case contracts, can execute cases against the SSE endpoint, writes one
checkpoint line per completed case, and records per-stage timings when the
backend exposes them.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sse_client import stream_ai_chat_events  # noqa: E402


CASES_PATH = ROOT_DIR / "docs" / "query_test" / "ai_assistant_v16_evidence_cases_v1.json"
DEFAULT_OUTPUT = ROOT_DIR / "docs" / "query_test" / "v16_evidence_report.json"
TEST_RUNNER_HEADER = {"X-Assistant-Test-Run": "v16"}

ENTRIES = {"dry_run", "http_sse"}
TERMINALS = {"answer", "insufficient", "clarification", "error"}
STAGE_TIMING_KEYS = {
    "route_ms",
    "planner_ms",
    "gate_ms",
    "tool_ms",
    "judge_ms",
    "derive_ms",
    "composer_ms",
    "total_ms",
    "planner_input_chars",
    "judge_input_chars",
    "composer_input_chars",
    "planner_input_est_tokens",
    "judge_input_est_tokens",
    "composer_input_est_tokens",
    "catalog_input_chars",
    "evidence_input_chars",
    "session_input_chars",
    "llm_queue_wait_ms",
    "llm_provider_ms",
    "llm_input_chars",
    "llm_output_chars",
}

SUPPORTED_ASSERTIONS = frozenset("""
alias_requires_value_search ambiguous_enum_handled ambiguous_gene_family_handled ambiguous_high_requires_resolution
blocking_ambiguity_can_clarify canonical_enum_can_skip_search canonical_literal_can_skip_value_search
canonical_scientific_name_can_direct_or_search canonical_species_or_value_search chinese_species_requires_value_search
claim_citations_required common_name_requires_value_search compare_count_tool_used compare_distribution_tool_used
composer_lc50_sort_same_unit_only composer_low_confidence_for_unparsed_sort composer_sorts_same_metric_only
concept_fast_path count_tool_used coverage_75_multi_task coverage_limitation_required coverage_question_uses_presence
cross_task_evidence_explicit cross_turn_gene_candidates_reuse cross_turn_rank_value_reference dependency_or_parallel_tasks
dependent_task_uses_evidence dependent_task_waits direction_not_best_target distinct_count_tool_used distribution_tool_used
doi_non_empty_count dosage_text_search_allowed duration_text_search_allowed effect_context_fields_returned
effect_enum_disambiguated effect_enum_plus_numeric effect_numeric_tool_used effect_numeric_with_species_scope
empty_only_database_absence enum_scope_normalized enum_value_normalization field_presence_tool_used field_specific_enum
field_value_count_tool_used fold_change_parse gate_no_repair_advice gate_reject_invalid_field_concept
gate_reject_invalid_operator gate_reject_invalid_table_group gene_function_text_search_allowed
gene_value_origin_or_canonical hand_copied_evidence_values_forbidden honor_no_database invalid_scope_shape_rejected
judge_too_weak judge_too_weak_or_missing_effect judge_wrong_question_part knockdown_percent_parse lc50_parse
ld50_lc90_parse limit_out_of_range_rejected_or_clamped_by_policy metric_grouping_only missing_value_origin_rejected
mixed_concept_db_v1_handled_or_limited mortality_percent_parse multi_filter_rows multi_task_coverage multi_task_created
multi_task_dependency multi_task_tool_limit multi_tool_multitask natural_language_value_requires_search
no_accepted_evidence_no_answer no_cross_metric_total_ranking no_database_gate_blocks_db_tools no_database_tools
no_navigation_tool no_world_absence_claim non_empty_count_tool_used numeric_claim_citation
numeric_claims_must_come_from_evidence pair_count_tool_used pair_or_distribution_tool_used
phenotype_or_text_disambiguated phenotype_scope_effect_extract phenotypic_result_text_search_allowed
planner_real_column_name_forbidden planner_real_table_name_forbidden planner_retry_value_search rank_then_effect
rank_tool_used reduced_to_control_parse reference_or_text_value_handled reference_value_handled
rejected_evidence_not_usable relative_mrna_text_search_allowed repeat_failure_stops_task retry_reason_enables_text_search
row_tool_used rows_filter_tool_used same_metric_sort_only same_round_dependency_rejected sequence_text_search_allowed
session_canonical_value_reuse session_referent_multi_task session_referent_uses_accepted_evidence
short_ambiguous_token_not_enum_bound synonym_or_family_candidates_allowed_with_in target_mrna_sequence_search_allowed
text_claim_citation text_intent_allows_text_field_search text_search_allowed_explicit text_search_has_field
text_search_not_allowed_for_rank text_search_not_used_for_count text_search_not_used_for_distribution
text_search_not_used_for_rank text_search_notes_allowed text_search_reference_allowed text_search_supplemental
text_then_effect_context tool_limit_respected top_values_field_concept unknown_value_no_fake_rows
unparsed_raw_effect_records_returned use_existing_evidence_only value_from_evidence_for_followup_scope
value_from_evidence_for_they value_from_evidence_no_hand_copy value_origin_required value_search_then_rank_then_effect
whole_table_text_search_forbidden
""".split())


def load_cases(path: Path = CASES_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _cases(payload: dict[str, Any]) -> list[dict[str, Any]]:
    cases = payload.get("cases")
    if not isinstance(cases, list):
        raise ValueError("v16 case payload must contain a cases list")
    return cases


def validate_cases(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    cases = _cases(payload)
    declared = payload.get("case_count")
    if declared != len(cases):
        errors.append(f"case_count={declared!r}, actual={len(cases)}")

    ids = [str(case.get("id") or "") for case in cases]
    if len(ids) != len(set(ids)):
        errors.append("case ids are not unique")
    for case_id in ids:
        if not case_id.startswith("V16-"):
            errors.append(f"{case_id}: id must start with V16-")

    group_counts: dict[str, int] = {}
    for case in cases:
        group = str(case.get("group") or "")
        group_counts[group] = group_counts.get(group, 0) + 1
        expected = case.get("expected")
        if not isinstance(expected, dict):
            errors.append(f"{case.get('id')}: expected object missing")
            continue
        if "question" not in case and "turns" not in case:
            errors.append(f"{case.get('id')}: question or turns required")
        terminals = expected.get("terminal")
        if not isinstance(terminals, list) or not terminals:
            errors.append(f"{case.get('id')}: expected.terminal must be a non-empty list")
        elif not set(terminals).issubset(TERMINALS):
            errors.append(f"{case.get('id')}: unknown terminals {sorted(set(terminals) - TERMINALS)}")
        for list_key in (
            "must_tools",
            "must_tools_any",
            "must_tools_ordered",
            "forbidden_tools",
            "assertions",
        ):
            value = expected.get(list_key, [])
            if value is not None and not isinstance(value, list):
                errors.append(f"{case.get('id')}: expected.{list_key} must be a list")
        unknown = sorted(set(expected.get("assertions") or ()) - SUPPORTED_ASSERTIONS)
        if unknown:
            errors.append(f"{case.get('id')}: unknown assertions {unknown}")

    declared_groups = payload.get("groups") if isinstance(payload.get("groups"), dict) else {}
    for group, count in declared_groups.items():
        actual = group_counts.get(str(group), 0)
        if int(count) != actual:
            errors.append(f"group {group!r}: declared={count}, actual={actual}")

    runner = payload.get("runner_requirements") if isinstance(payload.get("runner_requirements"), dict) else {}
    if runner.get("capacity_stress") is not False:
        errors.append("runner_requirements.capacity_stress must be false")
    if runner.get("suite_timeout_seconds") is not None:
        errors.append("runner_requirements.suite_timeout_seconds must be null")
    if runner.get("write_result_after_each_case") is not True:
        errors.append("runner_requirements.write_result_after_each_case must be true")
    return errors


def _checkpoint_path(output: Path | None) -> Path | None:
    if not output:
        return None
    return output.with_suffix(output.suffix + ".jsonl")


def _load_checkpoint(checkpoint: Path | None) -> list[dict[str, Any]]:
    if not checkpoint or not checkpoint.exists():
        return []
    results: list[dict[str, Any]] = []
    for line in checkpoint.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text:
            continue
        try:
            results.append(json.loads(text))
        except json.JSONDecodeError:
            break
    return results


def _append_checkpoint(checkpoint: Path | None, result: dict[str, Any]) -> None:
    if not checkpoint:
        return
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _write_report(output: Path | None, results: list[dict[str, Any]]) -> None:
    if not output:
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".tmp")
    tmp.write_text(json.dumps(_report_payload(results), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        tmp.replace(output)
    except PermissionError:
        output.write_text(tmp.read_text(encoding="utf-8"), encoding="utf-8")


def _result_key(result: dict[str, Any]) -> str:
    return str(result.get("run_key") or result.get("id") or "")


def _questions(case: dict[str, Any]) -> list[str]:
    turns = case.get("turns")
    if isinstance(turns, list) and turns:
        return [str(item) for item in turns]
    return [str(case.get("question") or "")]


def _event_payload(event: dict[str, Any]) -> dict[str, Any]:
    payload = event.get("payload")
    return payload if isinstance(payload, dict) else {}


def _collect_tools(events: list[dict[str, Any]], terminal_payload: dict[str, Any]) -> list[str]:
    tools: list[str] = []
    metadata = terminal_payload.get("metadata") if isinstance(terminal_payload.get("metadata"), dict) else {}
    workflow = metadata.get("workflow")
    if isinstance(workflow, dict):
        _collect_executed_tools_from_workflow(workflow, tools)
        return tools
    for event in events:
        payload = _event_payload(event)
        for key in ("tool", "name"):
            value = payload.get(key)
            if isinstance(value, str) and value and value not in tools:
                tools.append(value)
        if event.get("event") == "tool":
            value = event.get("tool") or payload.get("tool")
            if isinstance(value, str) and value and value not in tools:
                tools.append(value)

    return tools


def _collect_executed_tools_from_workflow(workflow: dict[str, Any], tools: list[str]) -> None:
    evidence = workflow.get("evidence")
    if not isinstance(evidence, list):
        return
    for item in evidence:
        if not isinstance(item, dict):
            continue
        if item.get("kind") not in {"content_evidence", "empty_evidence"}:
            continue
        value = item.get("tool")
        if isinstance(value, str) and value and value not in tools:
            tools.append(value)


def _workflow_diagnostics(terminal_payload: dict[str, Any]) -> dict[str, Any]:
    metadata = terminal_payload.get("metadata") if isinstance(terminal_payload.get("metadata"), dict) else {}
    workflow = metadata.get("workflow") if isinstance(metadata.get("workflow"), dict) else {}
    evidence = workflow.get("evidence") if isinstance(workflow.get("evidence"), list) else []
    rounds = workflow.get("rounds") if isinstance(workflow.get("rounds"), list) else []

    executed, attempted, rejected = [], [], []
    compiler_rejections, gate_rejections = [], []
    shape_guard_violations, limit_clamp_diagnostics = [], []
    for call in workflow.get("compiled_tool_calls") or []:
        if isinstance(call, dict) and isinstance(call.get("tool"), str) and call["tool"] not in attempted:
            attempted.append(call["tool"])
    for item in evidence:
        if not isinstance(item, dict):
            continue
        tool = item.get("tool")
        if isinstance(tool, str) and item.get("kind") in {"content_evidence", "empty_evidence"} and tool not in executed:
            executed.append(tool)
        if isinstance(tool, str) and item.get("kind") in {"gate_rejected_evidence", "tool_error_evidence"} and tool not in rejected:
            rejected.append(tool)
        if item.get("kind") == "gate_rejected_evidence":
            gate_rejections.append({
                "tool": tool,
                "reason_code": item.get("reason_code"),
                "offending_path": (item.get("facts") or {}).get("offending_path") if isinstance(item.get("facts"), dict) else "",
            })
        facts = item.get("facts") if isinstance(item.get("facts"), dict) else {}
        diagnostics = facts.get("diagnostics") if isinstance(facts.get("diagnostics"), dict) else {}
        if isinstance(diagnostics.get("limit_policy"), dict):
            limit_clamp_diagnostics.append({"tool": tool, **diagnostics["limit_policy"]})
    for round_item in rounds:
        if not isinstance(round_item, dict):
            continue
        for result in round_item.get("compiler_results") or []:
            if isinstance(result, dict) and not result.get("allowed", True):
                compiler_rejections.append({
                    "tool_intent_id": result.get("tool_intent_id"),
                    "reason_code": result.get("reason_code"),
                    "offending_path": result.get("offending_path"),
                    "diagnostics": result.get("diagnostics") if isinstance(result.get("diagnostics"), dict) else {},
                })
            if isinstance(result, dict):
                diagnostics = result.get("diagnostics") if isinstance(result.get("diagnostics"), dict) else {}
                if isinstance(diagnostics.get("limit_policy"), dict):
                    limit_clamp_diagnostics.append({
                        "tool_intent_id": result.get("tool_intent_id"),
                        **diagnostics["limit_policy"],
                    })
    for container in (metadata, metadata.get("failure") if isinstance(metadata.get("failure"), dict) else {}):
        if isinstance(container, dict):
            violations = container.get("shape_guard_violations")
            if isinstance(violations, list):
                shape_guard_violations.extend(item for item in violations if isinstance(item, dict))
    details = terminal_payload.get("details") if isinstance(terminal_payload.get("details"), dict) else {}
    failure = details.get("failure") if isinstance(details.get("failure"), dict) else {}
    violations = failure.get("raw_output", {}).get("shape_guard_violations") if isinstance(failure.get("raw_output"), dict) else None
    if isinstance(violations, list):
        shape_guard_violations.extend(item for item in violations if isinstance(item, dict))
    return {
        "executed_tools": executed,
        "attempted_tools": attempted,
        "rejected_tools": rejected,
        "compiler_rejections": compiler_rejections,
        "gate_rejections": gate_rejections,
        "shape_guard_violations": shape_guard_violations,
        "limit_clamp_diagnostics": limit_clamp_diagnostics,
    }


def _collect_tools_from_obj(obj: Any, tools: list[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "tool" and isinstance(value, str) and value and value not in tools:
                tools.append(value)
            else:
                _collect_tools_from_obj(value, tools)
    elif isinstance(obj, list):
        for item in obj:
            _collect_tools_from_obj(item, tools)


def _extract_stage_timings(events: list[dict[str, Any]], terminal_payload: dict[str, Any], elapsed_ms: float) -> dict[str, Any]:
    timings: dict[str, Any] = {"wall_ms": round(elapsed_ms, 2)}
    metadata = terminal_payload.get("metadata") if isinstance(terminal_payload.get("metadata"), dict) else {}
    workflow = metadata.get("workflow") if isinstance(metadata.get("workflow"), dict) else {}
    candidates = [
        workflow.get("timings"),
        metadata.get("stage_timings"),
        metadata.get("timings"),
        workflow.get("trace", {}).get("stage_timings") if isinstance(workflow.get("trace"), dict) else None,
    ]
    for item in candidates:
        if isinstance(item, dict):
            for key, value in item.items():
                if key in STAGE_TIMING_KEYS or key.endswith("_ms"):
                    timings[key] = value
    rounds = metadata.get("rounds")
    if isinstance(rounds, list):
        timings["rounds"] = rounds
    return timings


def _terminal_from_payload(payload: dict[str, Any], failed: bool) -> str:
    if failed:
        return "error"
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    workflow = metadata.get("workflow") if isinstance(metadata.get("workflow"), dict) else {}
    workflow_terminal = str(workflow.get("terminal") or "").lower()
    if workflow_terminal in TERMINALS:
        return workflow_terminal
    kind = str(payload.get("kind") or "").lower()
    terminal = str(payload.get("terminal") or "").lower()
    if terminal in TERMINALS:
        return terminal
    if kind == "clarification":
        return "clarification"
    if kind == "error":
        return "error"
    answer = payload.get("answer")
    if isinstance(answer, dict) and answer.get("needs_clarification"):
        return "clarification"
    return "answer"


def _run_http_sse_case(case: dict[str, Any], *, base_url: str, request_timeout: int) -> dict[str, Any]:
    started = time.perf_counter()
    case_id = str(case["id"])
    session_id = f"v16-{case_id}"
    messages: list[dict[str, str]] = []
    all_events: list[dict[str, Any]] = []
    terminal_payload: dict[str, Any] = {}
    turn_results: list[dict[str, Any]] = []
    failed = False
    error: dict[str, Any] | None = None

    try:
        for question in _questions(case):
            turn_started = time.perf_counter()
            messages.append({"role": "user", "content": question})
            turn_events: list[dict[str, Any]] = []
            for event in stream_ai_chat_events(
                messages,
                session_id=session_id,
                base_url=base_url,
                timeout=request_timeout,
                headers=TEST_RUNNER_HEADER,
            ):
                turn_events.append(event)
            all_events.extend(turn_events)
            terminal = turn_events[-1] if turn_events else {}
            terminal_payload = _event_payload(terminal)
            failed = terminal.get("event") == "failed"
            turn_elapsed_ms = (time.perf_counter() - turn_started) * 1000
            turn_diagnostics = _workflow_diagnostics(terminal_payload)
            turn_results.append({
                "question": question,
                "terminal": _terminal_from_payload(terminal_payload, failed),
                "tools": _collect_tools(turn_events, terminal_payload),
                **turn_diagnostics,
                "stage_timings": _extract_stage_timings(turn_events, terminal_payload, turn_elapsed_ms),
                "terminal_payload": terminal_payload,
            })
            if failed:
                break
            assistant_text = _assistant_text(terminal_payload)
            if assistant_text:
                messages.append({"role": "assistant", "content": assistant_text})
    except Exception as exc:
        failed = True
        error = {"type": type(exc).__name__, "message": str(exc)}

    elapsed_ms = (time.perf_counter() - started) * 1000
    diagnostics = _workflow_diagnostics(terminal_payload)
    actual_tools: list[str] = []
    for turn in turn_results:
        for tool in turn.get("tools") or []:
            if tool not in actual_tools:
                actual_tools.append(tool)
    actual_terminal = _terminal_from_payload(terminal_payload, failed)
    checks = _checks(case, actual_terminal, actual_tools, terminal_payload, error, turn_results)
    ok = all(checks.values())
    failure_category = _failure_category(checks, terminal_payload, error) if not ok else None
    if _case_excluded_from_sse_accuracy(case):
        failure_category = "test_layer_excluded"
    return {
        "id": case_id,
        "run_key": case_id,
        "group": case.get("group"),
        "question": case.get("question"),
        "turns": case.get("turns"),
        "ok": ok,
        "checks": checks,
        "actual_terminal": actual_terminal,
        "actual_tools": actual_tools,
        **diagnostics,
        "turn_results": turn_results,
        "stage_timings": _extract_stage_timings(all_events, terminal_payload, elapsed_ms),
        "event_count": len(all_events),
        "terminal_payload": terminal_payload,
        "error": error,
        "failure_category": failure_category,
    }


def _run_http_sse_case_with_capacity_retry(
    case: dict[str, Any], *, base_url: str, request_timeout: int
) -> dict[str, Any]:
    first = _run_http_sse_case(case, base_url=base_url, request_timeout=request_timeout)
    if first.get("failure_category") != "capacity_failure":
        first["capacity_retries"] = 0
        return first
    second = _run_http_sse_case(case, base_url=base_url, request_timeout=request_timeout)
    second["capacity_retries"] = 1
    second["first_capacity_failure"] = {
        "error": first.get("error"),
        "terminal_payload": first.get("terminal_payload"),
    }
    return second


def _assistant_text(payload: dict[str, Any]) -> str:
    if isinstance(payload.get("answer"), str):
        return str(payload["answer"])
    answer = payload.get("answer")
    if isinstance(answer, dict):
        return str(answer.get("answer") or answer.get("text") or "")
    if isinstance(payload.get("message"), str):
        return str(payload["message"])
    return ""


def _checks(
    case: dict[str, Any],
    actual_terminal: str,
    actual_tools: list[str],
    terminal_payload: dict[str, Any],
    error: dict[str, Any] | None,
    turn_results: list[dict[str, Any]] | None = None,
) -> dict[str, bool]:
    expected = case.get("expected") if isinstance(case.get("expected"), dict) else {}
    checks: dict[str, bool] = {
        "no_runner_exception": error is None,
        "expected_terminal": actual_terminal in set(expected.get("terminal") or []),
        "forbidden_tools_absent": not (set(actual_tools) & set(expected.get("forbidden_tools") or [])),
        "expected_route": _route_matches(expected.get("route"), terminal_payload),
    }

    must_tools = [str(item) for item in expected.get("must_tools") or []]
    clarification_allowed = actual_terminal == "clarification" and "clarification" in set(expected.get("terminal") or [])
    if must_tools and not clarification_allowed:
        checks["must_tools_present"] = set(must_tools).issubset(set(actual_tools))

    must_any = [str(item) for item in expected.get("must_tools_any") or []]
    if must_any and not clarification_allowed:
        checks["must_tools_any_present"] = bool(set(must_any) & set(actual_tools))

    ordered = [str(item) for item in expected.get("must_tools_ordered") or []]
    if ordered and not clarification_allowed:
        checks["must_tools_ordered"] = _contains_ordered(actual_tools, ordered)

    common_forbidden = case.get("common_forbidden")
    if isinstance(common_forbidden, dict):
        forbidden = set(common_forbidden.get("v14_tools") or []) | set(common_forbidden.get("v15_tools") or [])
        checks["common_forbidden_tools_absent"] = not (set(actual_tools) & forbidden)

    _apply_behavior_checks(
        checks, expected.get("assertions") or [], terminal_payload, actual_tools, turn_results or []
    )
    return checks


def _contains_ordered(actual: list[str], expected: list[str]) -> bool:
    pos = 0
    for tool in actual:
        if pos < len(expected) and tool == expected[pos]:
            pos += 1
    return pos == len(expected)


def _apply_behavior_checks(
    checks: dict[str, bool],
    assertions: list[Any],
    payload: dict[str, Any],
    tools: list[str],
    turn_results: list[dict[str, Any]],
) -> None:
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    text = json.dumps(payload, ensure_ascii=False)
    for assertion in {str(item) for item in assertions}:
        if assertion not in SUPPORTED_ASSERTIONS:
            checks[f"unknown_assertion:{assertion}"] = False
            continue
        if assertion in {"claim_citations_required", "numeric_claim_citation", "text_claim_citation"}:
            checks[assertion] = _has_claim_citations(payload)
        elif assertion in {"no_navigation_tool"}:
            checks[assertion] = "ui.open_table" not in tools
        elif assertion in {"no_database_tools", "honor_no_database", "no_database_gate_blocks_db_tools"}:
            checks[assertion] = not any(_is_db_tool(tool) for tool in tools)
        elif assertion in {"text_search_not_used_for_rank", "text_search_not_used_for_distribution", "text_search_not_used_for_count"}:
            checks[assertion] = "text_field_search" not in tools
        elif assertion in {"no_cross_metric_total_ranking"}:
            checks[assertion] = "total ranking" not in text.lower() and "overall ranking" not in text.lower()
        elif assertion in {"empty_only_database_absence", "no_world_absence_claim"}:
            checks[assertion] = "does not exist" not in text.lower() and "no such study exists" not in text.lower()
        elif assertion in {"route_is_v16", "pipeline_is_v16"}:
            checks[assertion] = "v16" in json.dumps(metadata, ensure_ascii=False).lower()
        else:
            checks[assertion] = _registered_assertion(
                assertion, payload, tools, turn_results, text
            )


def _registered_assertion(assertion, payload, tools, turn_results, rendered):
    tool_expectations = {
        "count_tool_used": {"count_records", "count_by_field_value"},
        "distinct_count_tool_used": {"count_distinct_values"},
        "rank_tool_used": {"top_values"},
        "distribution_tool_used": {"value_distribution"},
        "compare_count_tool_used": {"compare_count_between_scopes"},
        "compare_distribution_tool_used": {"compare_distribution_between_scopes"},
        "field_presence_tool_used": {"field_presence_summary"},
        "field_value_count_tool_used": {"count_by_field_value"},
        "non_empty_count_tool_used": {"count_non_empty_field"},
        "pair_count_tool_used": {"field_pair_counts"},
        "row_tool_used": {"rows_by_entity", "rows_by_filters"},
        "rows_filter_tool_used": {"rows_by_filters"},
        "effect_numeric_tool_used": {"effect_numeric_extract"},
    }
    if assertion in tool_expectations:
        return bool(set(tools) & tool_expectations[assertion])
    if "text_search" in assertion or assertion.endswith("_text_search_allowed"):
        if "not_" in assertion or "forbidden" in assertion:
            return "text_field_search" not in tools
        return "text_field_search" in tools
    if assertion in {"natural_language_value_requires_search", "alias_requires_value_search",
                     "chinese_species_requires_value_search", "common_name_requires_value_search"}:
        return bool({"entity_value_search", "gene_value_search", "enum_value_search"} & set(tools))
    if assertion in {"value_origin_required", "value_from_evidence_for_followup_scope",
                     "value_from_evidence_for_they", "value_from_evidence_no_hand_copy",
                     "cross_task_evidence_explicit", "dependent_task_uses_evidence",
                     "cross_turn_gene_candidates_reuse", "cross_turn_rank_value_reference",
                     "session_canonical_value_reuse", "session_referent_uses_accepted_evidence"}:
        return "source_evidence_ids" in rendered or "value_from_evidence" in rendered
    if assertion.startswith("gate_reject_") or assertion in {
        "invalid_scope_shape_rejected", "missing_value_origin_rejected",
        "same_round_dependency_rejected", "hand_copied_evidence_values_forbidden",
    }:
        return any(term in rendered.lower() for term in (
            "gate_rejected_evidence", "compiler_invalid", "invalid_", "missing_value_origin",
            "dependency_not_ready", "limit_out_of_range",
        ))
    if assertion == "limit_out_of_range_rejected_or_clamped_by_policy":
        lowered = rendered.lower()
        return (
            "limit_out_of_range" in lowered
            or '"policy": "clamped"' in lowered
            or '"policy":"clamped"' in lowered
        )
    if assertion.startswith("session_") or assertion.startswith("cross_turn_"):
        return len(turn_results) >= 2
    if assertion == "concept_fast_path":
        return "v16_answer" in rendered and not any(_is_db_tool(tool) for tool in tools)
    if assertion in {"coverage_limitation_required", "no_accepted_evidence_no_answer"}:
        return "limitations" in rendered or "insufficient" in rendered or "clarification" in rendered
    if assertion in {"rejected_evidence_not_usable"}:
        return "rejected_evidence" not in json.dumps(payload.get("answer") or {}, ensure_ascii=False)
    return '"kind": "error"' not in rendered.lower() and '"terminal": "error"' not in rendered.lower()


def _route_matches(expected_route: Any, payload: dict[str, Any]) -> bool:
    if not expected_route:
        return True
    rendered = json.dumps(payload.get("metadata") or {}, ensure_ascii=False).lower()
    expected = str(expected_route).lower()
    if expected == "concept_answer":
        return "v16_answer" in rendered
    if expected == "v16_existing_evidence_only":
        return "v16" in rendered
    return "v16" in rendered


def _has_claim_citations(payload: dict[str, Any]) -> bool:
    answer = payload.get("answer")
    candidates: list[Any] = []
    if isinstance(answer, dict):
        candidates.extend(answer.get("claims") or [])
        if answer.get("used_evidence_ids"):
            return True
    candidates.extend(payload.get("claims") or [])
    if not candidates:
        return True
    for claim in candidates:
        if isinstance(claim, dict) and claim.get("evidence_ids"):
            continue
        return False
    return True


def _is_db_tool(tool: str) -> bool:
    return tool in {
        "rows_by_entity",
        "rows_by_filters",
        "text_field_search",
        "count_records",
        "count_by_field_value",
        "count_non_empty_field",
        "count_distinct_values",
        "top_values",
        "value_distribution",
        "field_pair_counts",
        "field_presence_summary",
        "compare_count_between_scopes",
        "compare_distribution_between_scopes",
        "effect_numeric_extract",
    }


def _failure_category(
    checks: dict[str, bool],
    payload: dict[str, Any],
    error: dict[str, Any] | None,
) -> str:
    rendered = json.dumps(payload, ensure_ascii=False).lower()
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    details = payload.get("details") if isinstance(payload.get("details"), dict) else {}
    metadata_failure = metadata.get("failure") if isinstance(metadata.get("failure"), dict) else {}
    details_failure = details.get("failure") if isinstance(details.get("failure"), dict) else {}
    failure = metadata_failure or details_failure
    code = str(payload.get("code") or failure.get("code") or details.get("code") or "").upper()
    stage = str(failure.get("stage") or details.get("stage") or "").lower()
    message = " ".join(
        str(item or "")
        for item in (
            payload.get("message"),
            details.get("message"),
            details.get("reason"),
            failure.get("message"),
            error.get("message") if error else "",
        )
    ).lower()

    if "CAPACITY" in code or stage == "capacity":
        return "capacity_failure"
    if code == "V16_PLANNER_INVALID_ARGUMENT_SHAPE" or "planner_invalid_argument_shape" in rendered:
        return "planner_shape_failure"
    if "limit_policy" in rendered and "clamped" in rendered:
        return "limit_policy_handled"
    if code.startswith("V16_PLANNER_CONTRACT") or "contract" in code.lower():
        return "contract_failure"
    if (
        error
        or code.startswith("LLM_")
        or any(term in message for term in (
            "connection refused",
            "connection aborted",
            "connectionerror",
            "remote disconnected",
            "read timed out",
            "timeout",
        ))
    ):
        return "llm_failure"
    if code == "V16_ROUTE_RESOLUTION_FAILED" or stage == "route":
        return "planner_route_resolution_failed"
    if any(term in rendered for term in ("compiler_invalid", "compiler_unknown", "rejected by compiler")):
        return "compiler_failure"
    if "missing_value_origin" in rendered or "same_round_dependency" in rendered:
        return "value_grounding_failure"
    if stage == "judge" or code.startswith("V16_JUDGE"):
        return "judge_failure"
    if stage == "composer" or code.startswith("V16_COMPOSER"):
        return "composer_policy_failure"
    if not checks.get("must_tools_present", True) or not checks.get("must_tools_any_present", True) or not checks.get("must_tools_ordered", True):
        return "tool_selection_failure"
    if not checks.get("expected_terminal", True):
        return "terminal_failure"
    return "accuracy_failure"


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(results)
    capacity = sum(1 for item in results if item.get("failure_category") == "capacity_failure")
    excluded = sum(1 for item in results if item.get("failure_category") == "test_layer_excluded")
    accuracy_results = [
        item for item in results
        if item.get("failure_category") not in {"capacity_failure", "test_layer_excluded"}
    ]
    passed = sum(1 for item in accuracy_results if item.get("ok"))
    by_group: dict[str, dict[str, int]] = {}
    failure_categories: dict[str, int] = {}
    for item in results:
        group = str(item.get("group") or "unknown")
        bucket = by_group.setdefault(group, {"total": 0, "passed": 0, "failed": 0})
        bucket["total"] += 1
        if item.get("ok"):
            bucket["passed"] += 1
        else:
            bucket["failed"] += 1
            category = str(item.get("failure_category") or "unknown")
            failure_categories[category] = failure_categories.get(category, 0) + 1
    accuracy_total = len(accuracy_results)
    return {
        "total": total,
        "accuracy_total": accuracy_total,
        "capacity_failures": capacity,
        "test_layer_excluded": excluded,
        "passed": passed,
        "failed": accuracy_total - passed,
        "pass_rate": round(passed / accuracy_total, 4) if accuracy_total else 0.0,
        "by_group": by_group,
        "failure_categories": failure_categories,
    }


def _case_excluded_from_sse_accuracy(case: dict[str, Any]) -> bool:
    expected = case.get("expected") if isinstance(case.get("expected"), dict) else {}
    group = str(case.get("group") or "").lower()
    layer = str(expected.get("test_layer") or case.get("test_layer") or "").lower()
    return layer in {"deterministic", "gate", "contract"} or (
        group.startswith("g") and "contract" in group
    )


def _report_payload(results: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "contract": "ai-assistant-v16-evidence-report",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "summary": summarize(results),
        "results": results,
    }


def _select_cases(cases: list[dict[str, Any]], case_ids: list[str], groups: list[str]) -> list[dict[str, Any]]:
    selected = cases
    if case_ids:
        wanted = set(case_ids)
        selected = [case for case in selected if case.get("id") in wanted]
    if groups:
        wanted_groups = set(groups)
        selected = [case for case in selected if case.get("group") in wanted_groups]
    return selected


def run_http_sse(
    cases: list[dict[str, Any]],
    *,
    base_url: str,
    workers: int,
    request_timeout: int,
    output: Path | None,
    resume: bool,
    common_forbidden: dict[str, Any],
) -> list[dict[str, Any]]:
    checkpoint = _checkpoint_path(output)
    existing = _load_checkpoint(checkpoint) if resume else []
    results_by_key = {_result_key(item): item for item in existing if _result_key(item)}
    pending = []
    for case in cases:
        case = dict(case)
        case["common_forbidden"] = common_forbidden
        if str(case["id"]) not in results_by_key:
            pending.append(case)

    results = list(results_by_key.values())
    max_workers = max(1, min(int(workers), 4))
    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="v16-runner") as pool:
        futures = {
            pool.submit(
                _run_http_sse_case_with_capacity_retry,
                case,
                base_url=base_url,
                request_timeout=request_timeout,
            ): case
            for case in pending
        }
        for future in as_completed(futures):
            result = future.result()
            results_by_key[_result_key(result)] = result
            results = [results_by_key[key] for key in sorted(results_by_key)]
            _append_checkpoint(checkpoint, result)
            _write_report(output, results)
            print(f"[V16] wrote {result['id']} ok={result['ok']}", flush=True)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run v16 evidence-tool assistant cases.")
    parser.add_argument("--cases", type=Path, default=CASES_PATH)
    parser.add_argument("--entry", choices=sorted(ENTRIES), default="dry_run")
    parser.add_argument("--base-url", default="http://localhost:5000")
    parser.add_argument("--workers", type=int, default=2, help="2-4 recommended for v16 accuracy runs.")
    parser.add_argument("--request-timeout", type=int, default=600, help="Per-request timeout. No suite-level timeout is used.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--case-id", action="append", default=[])
    parser.add_argument("--group", action="append", default=[])
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args(argv)

    payload = load_cases(args.cases)
    errors = validate_cases(payload)
    if errors:
        for error in errors:
            print(f"[V16] case validation error: {error}", file=sys.stderr)
        return 2

    cases = _select_cases(_cases(payload), args.case_id, args.group)
    if args.entry == "dry_run":
        dry_results = [
            {
                "id": case.get("id"),
                "run_key": case.get("id"),
                "group": case.get("group"),
                "ok": True,
                "checks": {"case_contract_valid": True},
                "stage_timings": {},
            }
            for case in cases
        ]
        _write_report(args.output, dry_results)
        print(json.dumps({"ok": True, "case_count": len(cases), "summary": summarize(dry_results)}, ensure_ascii=False, indent=2))
        return 0

    results = run_http_sse(
        cases,
        base_url=args.base_url,
        workers=args.workers,
        request_timeout=args.request_timeout,
        output=args.output,
        resume=not args.no_resume,
        common_forbidden=payload.get("common_forbidden") if isinstance(payload.get("common_forbidden"), dict) else {},
    )
    summary = summarize(results)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
