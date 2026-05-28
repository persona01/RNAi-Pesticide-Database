"""Generate a step-by-step report for the AI assistant pipeline.

This script is intended for diagnosis. It records where a request
transitions from one stage to the next and where it fails:

  input -> intent routing -> hint extraction -> retrieval
       -> multi-task gate/decomposition -> skeleton building
       -> validation -> execution -> normalization/summarization
       -> final response

Usage examples:
  python backend/scripts/report_ai_flow.py "How many entries do we have in MIGS?"
  python backend/scripts/report_ai_flow.py --case-id sql_count_migs_11
  python backend/scripts/report_ai_flow.py --case-id sql_count_migs_11 --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
sys.path.append(str(BACKEND_DIR))

from runtime_env import load_backend_env
load_backend_env()

from config import APP_ENV, DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL  # noqa: E402
from services.ai_service import (  # noqa: E402
    _api_config,
    _call_answer_llm,
    _call_llm,
    _clarification_gate,
    _clarification_response,
    _components,
    _is_product_help_query,
    _parse_plan,
    _planner_prompt,
)
from services.rarity_gate import RarityGate  # noqa: E402
from services.multi_task_decomposer import DependencyType  # noqa: E402


CASES_PATH = SCRIPT_DIR / "ai_acceptance_cases.json"


def _compact(value: Any, *, depth: int = 3, max_items: int = 4, max_str: int = 240) -> Any:
    """Recursively compact a value so the report stays readable."""
    if depth <= 0:
        if isinstance(value, (dict, list, tuple, set)):
            return f"<{type(value).__name__} len={len(value)}>"
        if isinstance(value, str) and len(value) > max_str:
            return value[:max_str] + "..."
        return value

    if is_dataclass(value):
        return _compact(asdict(value), depth=depth - 1, max_items=max_items, max_str=max_str)
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return _compact(value.to_dict(), depth=depth - 1, max_items=max_items, max_str=max_str)
        except Exception:
            pass
    if isinstance(value, dict):
        items = list(value.items())
        compacted = {}
        for key, item in items[:max_items]:
            compacted[key] = _compact(item, depth=depth - 1, max_items=max_items, max_str=max_str)
        if len(items) > max_items:
            compacted["..."] = f"+{len(items) - max_items} more"
        return compacted
    if isinstance(value, (list, tuple, set)):
        seq = list(value)
        compacted = [_compact(item, depth=depth - 1, max_items=max_items, max_str=max_str) for item in seq[:max_items]]
        if len(seq) > max_items:
            compacted.append(f"... +{len(seq) - max_items} more")
        return compacted
    if isinstance(value, str):
        return value if len(value) <= max_str else value[:max_str] + "..."
    return value


def _step(report: dict, name: str, fn):
    start = time.perf_counter()
    try:
        value = fn()
        report["steps"].append(
            {
                "name": name,
                "ok": True,
                "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                "data": _compact(value),
            }
        )
        return value
    except Exception as exc:
        report["steps"].append(
            {
                "name": name,
                "ok": False,
                "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                "error": str(exc),
            }
        )
        raise


def _load_cases() -> list[dict[str, Any]]:
    with CASES_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _find_case(case_id: str) -> dict[str, Any] | None:
    for case in _load_cases():
        if case.get("id") == case_id:
            return case
    return None


def _summarize_tool_result(tool_result) -> dict[str, Any]:
    if tool_result is None:
        return {}
    if hasattr(tool_result, "to_dict"):
        data = tool_result.to_dict()
    else:
        data = {
            "tool": getattr(tool_result, "tool", None),
            "columns": getattr(tool_result, "columns", []),
            "rows": getattr(tool_result, "rows", []),
            "warnings": getattr(tool_result, "warnings", []),
        }
    data["row_count"] = len(data.get("rows", []))
    data["sample_rows"] = _compact(data.get("rows", [])[:3])
    return _compact(data)


def _summarize_plan(plan: dict | None) -> dict[str, Any]:
    if not plan:
        return {}
    return _compact(
        {
            "tool": plan.get("tool"),
            "task_type": plan.get("task_type"),
            "tables": plan.get("tables", []),
            "select": plan.get("select", []),
            "filters": plan.get("filters", []),
            "aggregations": plan.get("aggregations", []),
            "group_by": plan.get("group_by", []),
            "order_by": plan.get("order_by", []),
            "limit": plan.get("limit"),
        }
    )


def _summarize_skeleton(skeleton) -> dict[str, Any]:
    if skeleton is None:
        return {}
    return _compact(
        {
            "operation": getattr(skeleton.operation, "value", skeleton.operation),
            "tables": skeleton.tables,
            "filters": skeleton.filters,
            "select": skeleton.select,
            "aggregations": skeleton.aggregations,
            "group_by": skeleton.group_by,
            "order_by": skeleton.order_by,
            "limit": skeleton.limit,
            "output_mode": skeleton.output_mode,
            "pending_slot": skeleton.pending_slot,
            "resolved_slots": skeleton.resolved_slots,
            "slot_provenance": skeleton.slot_provenance,
            "dependency": skeleton.dependency,
            "subquestion_id": skeleton.subquestion_id,
            "scope_reason": skeleton.scope_reason,
            "scope_provenance": skeleton.scope_provenance,
            "locked_fields": sorted(skeleton.locked_fields),
        }
    )


def _summarize_context(context: dict[str, Any]) -> dict[str, Any]:
    return _compact(
        {
            "schema_fields": context.get("schema_fields", []),
            "schema_matches": context.get("schema_matches", []),
            "entity_hints": context.get("entity_hints", {}),
            "gene_candidates": context.get("gene_candidates", []),
            "pattern_candidates": context.get("pattern_candidates", []),
            "value_mappings": context.get("value_mappings", []),
            "frontend_actions": context.get("frontend_actions", []),
        }
    )


def _question_input(args: argparse.Namespace) -> tuple[str, str]:
    if args.question:
        return args.question, args.session_key
    if args.case_id:
        case = _find_case(args.case_id)
        if not case:
            raise SystemExit(f"Case not found: {args.case_id}")
        return case["question"], args.session_key or case.get("id", "default")
    cases = _load_cases()
    if not cases:
        raise SystemExit("No acceptance cases found.")
    case = cases[0]
    return case["question"], args.session_key or case.get("id", "default")


def trace_question(question: str, session_key: str) -> dict[str, Any]:
    load_backend_env()
    retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer = _components()
    rarity_gate = RarityGate()

    report: dict[str, Any] = {
        "question": question,
        "session_key": session_key,
        "environment": {
            "app_env": APP_ENV,
            "deepseek_api_base": DEEPSEEK_API_BASE,
            "deepseek_model": DEEPSEEK_MODEL,
            "api_key_present": bool(DEEPSEEK_API_KEY or os.environ.get("OPENAI_API_KEY")),
        },
        "steps": [],
        "subtasks": [],
        "final": {},
    }

    intent, route_hints = _step(report, "route_intent", lambda: retriever.route_intent(question))
    hints = _step(report, "extract_hints", lambda: retriever.extract_hints(question))
    hints.update(route_hints)
    context = _step(report, "retrieve_context", lambda: retriever.retrieve(question, intent, hints))

    report["stages"] = {
        "intent": getattr(intent, "value", str(intent)),
        "route_hints": _compact(route_hints),
        "hints": _compact(hints),
        "context": _summarize_context(context),
    }

    rarity_decision = _step(report, "rarity_gate", lambda: rarity_gate.evaluate(question, hints))
    if getattr(rarity_decision, "required", False):
        report["stages"]["rarity_gate"] = _compact(rarity_decision)
        response = {
            "intent": "chat_qa",
            "mode": "answer",
            "content": "rare_ambiguous",
            "markdown": "rare_ambiguous",
            "metadata": {
                "answer_mode": "rare_ambiguous",
                "ambiguity_reason": rarity_decision.reason_code,
            },
        }
        report["final"] = _compact(response)
        report["subtasks"] = []
        return report

    if _is_product_help_query(question):
        report["stages"]["help_short_circuit"] = True
        response = {
            "intent": "chat_qa",
            "mode": "answer",
            "content": "product_help",
            "markdown": "product_help",
            "metadata": {"answer_mode": "product_help"},
        }
        report["final"] = _compact(response)
        report["subtasks"] = []
        return report

    multi = _step(report, "multi_task_gate", lambda: decomposer.is_multi_task(question))
    sub_questions = [question]
    if multi:
        sub_questions = _step(report, "multi_task_decompose", lambda: decomposer.decompose(question))
    else:
        report["steps"].append(
            {
                "name": "multi_task_decompose",
                "ok": True,
                "duration_ms": 0.0,
                "data": "single-task path skipped decomposition",
            }
        )

    report["stages"]["multi_task"] = bool(multi)
    report["stages"]["sub_questions"] = [
        {
            "index": sq.index if hasattr(sq, "index") else i,
            "text": getattr(sq, "text", str(sq)),
            "dependency": getattr(getattr(sq, "dependency", None), "value", getattr(sq, "dependency", None)),
            "depends_on_indices": getattr(sq, "depends_on_indices", []),
        }
        for i, sq in enumerate(sub_questions)
    ]

    subtask_payloads: list[dict[str, Any]] = []
    shared_scope = {
        "table_hints": hints.get("table_hints", []),
        "entity_hints": hints.get("entity_hints", {}),
        "value_mappings": hints.get("value_mappings", []),
        "schema_matches": hints.get("schema_matches", []),
    }
    resolved_scope = _step(report, "resolve_scope", lambda: skeleton_builder.resolve_scope(question, hints))
    if resolved_scope.tables:
        shared_scope["table_hints"] = list(resolved_scope.tables)
    shared_scope["scope_reason"] = resolved_scope.reason
    shared_scope["scope_provenance"] = resolved_scope.provenance
    report["stages"]["scope"] = _compact(resolved_scope)

    for i, sq in enumerate(sub_questions):
        sq_text = getattr(sq, "text", str(sq))
        sq_dep = getattr(sq, "dependency", DependencyType.INDEPENDENT)
        sq_dep_value = getattr(sq_dep, "value", sq_dep)
        sq_hints = deepcopy(shared_scope)

        sub_trace = {
            "index": i,
            "question": sq_text,
            "dependency": sq_dep_value,
            "steps": [],
        }

        if sq_dep == DependencyType.POSTPROCESS_DEPENDENT:
            prior_success = any(item.get("status") == "success" for item in subtask_payloads)
            status = "postprocess" if prior_success else "failed"
            error = None if prior_success else "No grounded results available for analysis"
            sub_trace["branch"] = "postprocess"
            sub_trace["status"] = status
            if error:
                sub_trace["error"] = error
            subtask_payloads.append(
                {
                    "question": sq_text,
                    "plan": {},
                    "tool_result": None,
                    "status": status,
                    "error": error,
                }
            )
            report["subtasks"].append(sub_trace)
            continue

        skeleton = _step(sub_trace, "build_skeleton", lambda: skeleton_builder.build(sq_text, sq_hints))
        sub_trace["skeleton"] = _summarize_skeleton(skeleton)

        try:
            decision = _step(sub_trace, "clarification_gate", lambda: _clarification_gate.evaluate(sq_text, skeleton, sq_hints))
            if decision.required:
                sub_trace["branch"] = "clarify"
                response = _clarification_response(decision)
                sub_trace["response"] = _compact(response)
                subtask_payloads.append(
                    {
                        "question": sq_text,
                        "plan": {},
                        "tool_result": None,
                        "status": "success",
                        "error": None,
                    }
                )
                report["subtasks"].append(sub_trace)
                continue

            if skeleton.operation in ("navigate", "explain"):
                branch = getattr(skeleton.operation, "value", str(skeleton.operation))
                sub_trace["branch"] = branch
                if branch == "navigate":
                    routes = skeleton.tables or hints.get("table_hints", [])
                    response = {
                        "intent": "ui_route",
                        "mode": "ui_route",
                        "route_intents": routes,
                        "content": json.dumps(routes, ensure_ascii=False),
                    }
                elif branch == "explain":
                    def _safe_answer():
                        try:
                            return _call_answer_llm(sq_text, context)
                        except Exception as exc:
                            return f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"

                    text = _step(sub_trace, "answer_llm", _safe_answer)
                    response = {
                        "intent": "chat_qa",
                        "mode": "answer",
                        "content": text,
                        "markdown": text,
                    }
                sub_trace["response"] = _compact(response)
                subtask_payloads.append(
                    {
                        "question": sq_text,
                        "plan": {},
                        "tool_result": None,
                        "status": "success",
                        "error": None,
                    }
                )
                report["subtasks"].append(sub_trace)
                continue

            if skeleton.operation in ("list", "lookup") and skeleton.tables:
                plan = _step(sub_trace, "deterministic_plan", lambda: skeleton.to_plan_dict())
                plan = _step(sub_trace, "validate_and_fix_plan", lambda: validator.validate_and_fix_plan(plan))
                _step(sub_trace, "validate_plan", lambda: validator.validate(plan))
                tool_result = _step(sub_trace, "execute_plan", lambda: executor.execute(plan))
                response = _step(sub_trace, "summarize_single", lambda: synthesizer.synthesize(plan, tool_result, sq_text))
                sub_trace["plan"] = _summarize_plan(plan)
                sub_trace["tool_result"] = _summarize_tool_result(tool_result)
                sub_trace["response"] = _compact(response)
                subtask_payloads.append(
                    {
                        "question": sq_text,
                        "plan": plan,
                        "tool_result": tool_result,
                        "status": "success",
                        "error": None,
                    }
                )
                report["subtasks"].append(sub_trace)
                continue

            if skeleton.tables and skeleton.aggregations:
                plan = _step(sub_trace, "deterministic_plan", lambda: skeleton.to_plan_dict())
                plan = _step(sub_trace, "validate_and_fix_plan", lambda: validator.validate_and_fix_plan(plan))
                _step(sub_trace, "validate_plan", lambda: validator.validate(plan))
                tool_result = _step(sub_trace, "execute_plan", lambda: executor.execute(plan))
                response = _step(sub_trace, "summarize_single", lambda: synthesizer.synthesize(plan, tool_result, sq_text))
                sub_trace["plan"] = _summarize_plan(plan)
                sub_trace["tool_result"] = _summarize_tool_result(tool_result)
                sub_trace["response"] = _compact(response)
                subtask_payloads.append(
                    {
                        "question": sq_text,
                        "plan": plan,
                        "tool_result": tool_result,
                        "status": "success",
                        "error": None,
                    }
                )
                report["subtasks"].append(sub_trace)
                continue

            raw = _step(
                sub_trace,
                "planner_llm",
                lambda: _call_llm([
                    {"role": "system", "content": _planner_prompt(sq_text, context)},
                    {"role": "user", "content": sq_text},
                ]),
            )
            llm_plan = _step(sub_trace, "parse_planner_output", lambda: _parse_plan(raw["choices"][0]["message"]["content"]))
            if not llm_plan:
                raise RuntimeError("Planner returned no valid plan.")
            if (llm_plan.get("tool") or llm_plan.get("task_type")) == "clarify":
                raise RuntimeError("Planner requested clarification without a blocking ambiguity.")

            plan = _step(sub_trace, "merge_skeleton_and_plan", lambda: skeleton.merge_llm_plan(llm_plan))
            plan = _step(sub_trace, "validate_and_fix_plan", lambda: validator.validate_and_fix_plan(plan))
            _step(sub_trace, "validate_plan", lambda: validator.validate(plan))

            if plan.get("tool") == "answer":
                text = str(plan.get("text") or plan.get("answer") or plan.get("content") or "").strip()
                if not text:
                    text = _step(sub_trace, "answer_llm", lambda: _call_answer_llm(sq_text, context))
                response = {
                    "intent": "chat_qa",
                    "mode": "answer",
                    "content": text,
                    "markdown": text,
                    "metadata": {"answer_mode": "fallback_llm" if text.startswith("I could not generate") else "planner_text"},
                }
                sub_trace["plan"] = _summarize_plan(plan)
                sub_trace["response"] = _compact(response)
                subtask_payloads.append(
                    {
                        "question": sq_text,
                        "plan": plan,
                        "tool_result": None,
                        "status": "success",
                        "error": None,
                    }
                )
                report["subtasks"].append(sub_trace)
                continue

            tool_result = _step(sub_trace, "execute_plan", lambda: executor.execute(plan))
            response = _step(sub_trace, "summarize_single", lambda: synthesizer.synthesize(plan, tool_result, sq_text))
            sub_trace["plan"] = _summarize_plan(plan)
            sub_trace["tool_result"] = _summarize_tool_result(tool_result)
            sub_trace["response"] = _compact(response)
            subtask_payloads.append(
                {
                    "question": sq_text,
                    "plan": plan,
                    "tool_result": tool_result,
                    "status": "success",
                    "error": None,
                }
            )

        except Exception as exc:
            sub_trace["error"] = str(exc)
            subtask_payloads.append(
                {
                    "question": sq_text,
                    "plan": sub_trace.get("plan") or {},
                    "tool_result": None,
                    "status": "failed",
                    "error": str(exc),
                }
            )

        report["subtasks"].append(sub_trace)

    if multi and subtask_payloads:
        normalized = _step(report, "normalize_multi", lambda: result_normalizer.normalize_multi(subtask_payloads))
        final_response = _step(report, "summarize_multi", lambda: synthesizer.synthesize_multi(normalized))
    else:
        final_response = report["subtasks"][0].get("response", {}) if report["subtasks"] else {}

    report["final"] = _compact(final_response)
    return report


def _print_text_report(report: dict[str, Any]) -> None:
    print(f"Question: {report['question']}")
    print(f"Session: {report['session_key']}")
    env = report.get("environment", {})
    print(
        "Environment: "
        f"app_env={env.get('app_env')} "
        f"api_base={env.get('deepseek_api_base')} "
        f"model={env.get('deepseek_model')} "
        f"api_key_present={env.get('api_key_present')}"
    )
    print()

    print("Stages:")
    for step in report.get("steps", []):
        status = "PASS" if step.get("ok") else "FAIL"
        print(f"  [{status}] {step['name']} ({step.get('duration_ms', 0)} ms)")
        if step.get("error"):
            print(f"    error: {step['error']}")
        elif step.get("data") is not None:
            print(f"    data: {json.dumps(step['data'], ensure_ascii=False)}")
    print()

    print("Subtasks:")
    for subtask in report.get("subtasks", []):
        print(f"  - #{subtask.get('index')} dependency={subtask.get('dependency')} question={subtask.get('question')}")
        if subtask.get("branch"):
            print(f"    branch: {subtask['branch']}")
        if subtask.get("error"):
            print(f"    error: {subtask['error']}")
        if subtask.get("skeleton"):
            print(f"    skeleton: {json.dumps(subtask['skeleton'], ensure_ascii=False)}")
        if subtask.get("plan"):
            print(f"    plan: {json.dumps(subtask['plan'], ensure_ascii=False)}")
        if subtask.get("tool_result"):
            print(f"    tool_result: {json.dumps(subtask['tool_result'], ensure_ascii=False)}")
        if subtask.get("response"):
            print(f"    response: {json.dumps(subtask['response'], ensure_ascii=False)}")
    print()

    print("Final:")
    print(json.dumps(report.get("final", {}), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Trace the full AI assistant pipeline and print a diagnostic report.")
    parser.add_argument("question", nargs="?", help="Question to trace. If omitted, use --case-id or the first acceptance case.")
    parser.add_argument("--case-id", help="Use a question from backend/scripts/ai_acceptance_cases.json by id.")
    parser.add_argument("--session-key", default="diagnostic", help="Session key to use for clarification state.")
    parser.add_argument("--json", action="store_true", help="Print JSON only.")
    parser.add_argument("--output", help="Write the report JSON to a file.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    question, session_key = _question_input(args)
    report = trace_question(question, session_key)

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_text_report(report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
