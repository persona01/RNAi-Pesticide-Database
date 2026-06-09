"""Plan generation pipeline for production assistant flow."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from runtime_env import get_llm_runtime_settings

from .deepseek_http_client import post_chat_completions
from .plan_posthoc_guard import PlanPosthocGuard
from .sql_builder import SqlBuilder


VALID_TOOLS = {
    "sql_query",
    "answer",
    "open_table",
    "clarify",
    "data.query_records",
    "data.aggregate_records",
    "data.compare_records",
    "data.lookup_schema",
    "assistant.answer_concept",
    "assistant.clarify",
    "assistant.summarize_results",
    "ui.open_table",
}
DATA_TOOLS = {"sql_query", "data.query_records", "data.aggregate_records", "data.compare_records"}
VALID_TASKS = {"list", "lookup", "count", "rank", "distribution", "compare", "explain", "navigate", "clarify"}
SQL_TASKS = {"list", "lookup", "count", "rank", "distribution", "compare"}
VALID_PLAN_TYPES = {"single", "multi"}
VALID_DEPENDENCIES = {
    "independent",
    "shared_scope",
    "result_dependent",
    "postprocess_dependent",
    "comparison_dependent",
    "clarification_dependent",
}
TOOL_ALIASES = {"database_query": "sql_query", "query_database": "sql_query", "navigate": "open_table"}
TASK_ALIASES = {"ranking": "rank", "top": "rank", "instruction": "explain"}


@dataclass
class SingleTaskPlanResult:
    success: bool
    failure_reason: str = ""
    planner_source: str = "llm_tool_plan_v1"
    llm_raw: dict[str, Any] = field(default_factory=dict)
    llm_raw_plan: dict[str, Any] = field(default_factory=dict)
    normalized_plan: dict[str, Any] = field(default_factory=dict)
    guarded_plan: dict[str, Any] = field(default_factory=dict)
    implemented_plan: dict[str, Any] = field(default_factory=dict)
    accepted_plan: dict[str, Any] = field(default_factory=dict)
    contract_errors: list[dict[str, Any]] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)


@dataclass
class RequestPlanResult(SingleTaskPlanResult):
    plan_type: str = "single"
    shared_scope: dict[str, Any] = field(default_factory=dict)
    subplans: list[dict[str, Any]] = field(default_factory=list)
    implemented_subplans: list[dict[str, Any]] = field(default_factory=list)
    validated_subplans: list[dict[str, Any]] = field(default_factory=list)
    merge_plan: dict[str, Any] = field(default_factory=dict)


class PlanGenerationPipeline:
    """Generate and implement single- or multi-task request plans."""

    def __init__(
        self,
        *,
        llm_adapter: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        sql_builder: SqlBuilder | None = None,
        posthoc_guard: PlanPosthocGuard | None = None,
    ):
        self.llm_adapter = llm_adapter or self._live_llm_adapter
        self.sql_builder = sql_builder or SqlBuilder()
        self.posthoc_guard = posthoc_guard or PlanPosthocGuard(sql_builder=self.sql_builder)

    def run(self, ctx, hints: dict[str, Any] | None = None) -> RequestPlanResult:
        hints = dict(hints or {})
        evidence = self._build_evidence(ctx, hints)
        raw = self.llm_adapter({
            "query": ctx.query,
            "evidence": evidence,
        })
        evaluation = self._evaluate_raw_plan(ctx, raw, evidence, second_pass=False)
        regeneration_attempted = False
        raw_v2: dict[str, Any] = {}
        if evaluation["should_regenerate"]:
            regeneration_attempted = True
            raw_v2 = self.llm_adapter({
                "query": ctx.query,
                "evidence": evidence,
                "previous_plan": raw,
                "missing_report": evaluation["missing_report"],
                "instruction": "Regenerate. Include required fields explicitly or state explicit conflict. Do not rely on backend repair.",
            })
            evaluation = self._evaluate_raw_plan(ctx, raw_v2, evidence, second_pass=True)

        request_plan = evaluation["request_plan"]
        raw_plan = _extract_plan(raw_v2 if raw_v2 else raw)
        errors = evaluation["errors"]
        trace = evaluation["trace"]
        trace["evidence"] = evidence
        trace["raw_plan_v1"] = raw if isinstance(raw, dict) else {}
        trace["raw_plan_v2"] = raw_v2 if isinstance(raw_v2, dict) else {}
        trace["regeneration_attempted"] = regeneration_attempted

        accepted_subplans = evaluation["accepted_subplans"]
        normalized_subplans = evaluation["normalized_subplans"]
        guarded_subplans = evaluation["guarded_subplans"]

        accepted_plan = accepted_subplans[0] if accepted_subplans else {}
        guarded_plan = guarded_subplans[0] if guarded_subplans else {}
        normalized_plan = normalized_subplans[0] if normalized_subplans else {}
        result = RequestPlanResult(
            success=not errors,
            failure_reason=_failure_reason(errors),
            planner_source="llm_tool_plan_v2" if regeneration_attempted else "llm_tool_plan_v1",
            llm_raw=(raw_v2 if raw_v2 else raw) if isinstance((raw_v2 if raw_v2 else raw), dict) else {},
            llm_raw_plan=raw_plan,
            normalized_plan=normalized_plan,
            guarded_plan=guarded_plan,
            implemented_plan=accepted_plan,
            accepted_plan=accepted_plan,
            contract_errors=errors,
            trace=trace,
            plan_type=request_plan.get("plan_type") or "single",
            shared_scope=dict(request_plan.get("shared_scope") or {}),
            subplans=[dict(item) for item in request_plan.get("subplans") or []],
            implemented_subplans=[dict(item) for item in accepted_subplans if item],
            validated_subplans=[dict(item) for item in accepted_subplans if item],
            merge_plan=dict(request_plan.get("merge_plan") or {}),
        )
        self._apply_to_context(ctx, result)
        return result

    def _evaluate_raw_plan(self, ctx, raw: dict[str, Any], evidence: dict[str, Any], *, second_pass: bool) -> dict[str, Any]:
        request_plan = _extract_request_plan(raw)
        errors = _validate_request_plan_contract(request_plan)
        adapter_error = raw.get("error") if isinstance(raw, dict) else None
        if adapter_error:
            errors.insert(0, {"code": "adapter_error", "path": ["llm"], "message": str(adapter_error)})

        accepted_subplans: list[dict[str, Any]] = []
        normalized_subplans: list[dict[str, Any]] = []
        guarded_subplans: list[dict[str, Any]] = []
        guard_results: list[dict[str, Any]] = []
        should_regenerate = False
        missing_report: list[dict[str, Any]] = []
        trace: dict[str, Any] = {"subplan_traces": [], "guard_results": []}

        for idx, subplan in enumerate(request_plan.get("subplans") or []):
            normalized = _normalize_subplan(subplan, idx)
            guarded = _guard_plan(normalized)
            normalized_subplans.append(normalized)
            guarded_subplans.append(guarded)
            sub_errors = self._validate_route(ctx, guarded)
            if guarded.get("dependency") in {"postprocess_dependent", "clarification_dependent"}:
                accepted_subplans.append(guarded)
                continue
            guard_result = None
            if not sub_errors:
                guard_result = self.posthoc_guard.validate(guarded, evidence, second_pass=second_pass)
                guard_results.append(guard_result.to_regeneration_payload())
                trace["guard_results"].append({"id": guarded.get("id"), "status": guard_result.status, **guard_result.to_regeneration_payload()})
                if guard_result.status == "accept":
                    accepted_subplans.append(_flatten_guarded_plan(guard_result.accepted_plan))
                elif guard_result.status == "regenerate":
                    should_regenerate = True
                    missing_report.append({"subplan_id": guarded.get("id"), **guard_result.to_regeneration_payload()})
                else:
                    for error in _guard_errors(guard_result):
                        sub_errors.append(error)
            if sub_errors:
                for error in sub_errors:
                    errors.append({**error, "subplan_id": guarded.get("id")})
            elif guard_result is None:
                accepted_subplans.append(guarded)

        if not request_plan.get("subplans") and not errors:
            errors.append({"code": "no_plan", "path": ["plan"], "message": "LLM returned no extractable plan."})
        if should_regenerate and not second_pass:
            errors = [error for error in errors if error.get("code") in {"adapter_error", "no_plan"}]

        return {
            "request_plan": request_plan,
            "errors": errors,
            "accepted_subplans": accepted_subplans,
            "normalized_subplans": normalized_subplans,
            "guarded_subplans": guarded_subplans,
            "should_regenerate": should_regenerate and not second_pass,
            "missing_report": missing_report,
            "trace": trace,
        }

    def _build_evidence(self, ctx, hints: dict[str, Any]) -> dict[str, Any]:
        bound = getattr(ctx, "bound", None)
        trusted_slots = _normalize_trusted_slots(
            bound.to_metadata() if hasattr(bound, "to_metadata") else dict(getattr(ctx, "trusted_constraints", None) or {})
        )
        semantic_ir = _semantic_ir_to_dict(getattr(ctx, "semantic_ir", None))
        return {
            "query": getattr(ctx, "query", ""),
            "route_prior": dict(getattr(ctx, "route_prior", None) or {}),
            "trusted_slots": trusted_slots or {},
            "semantic_ir": semantic_ir,
            "retrieval_hints": {
                "table_hints": list(hints.get("table_hints") or []),
                "schema_matches": list(hints.get("schema_matches") or [])[:10],
                "value_mappings": list(hints.get("value_mappings") or [])[:10],
                "gene_candidates": list(hints.get("gene_candidates") or [])[:5],
                "entity_hints": hints.get("entity_hints") or {},
            },
        }

    def _live_llm_adapter(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_llm_runtime_settings()
        if not settings["api_key_present"]:
            return {"plan_type": "single", "goal": "", "subplans": [], "confidence": 0.0, "error": "api_key_missing"}
        prompt = json.dumps(payload, ensure_ascii=False, indent=2)
        try:
            response = post_chat_completions(
                base_url=str(settings["base_url"]),
                api_key=str(settings["api_key"]),
                payload={
                    "model": settings["model"],
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.0,
                    "max_tokens": 3000,
                    "response_format": {"type": "json_object"},
                },
                timeout=45,
            )
            response.raise_for_status()
            data = json.loads(response.json()["choices"][0]["message"]["content"])
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            return {"plan_type": "single", "goal": "", "subplans": [], "confidence": 0.0, "error": str(exc)[:300]}

    def _validate_route(self, ctx, plan: dict[str, Any]) -> list[dict[str, Any]]:
        errors: list[dict[str, Any]] = []
        decision = getattr(ctx, "decision", None)
        requires_sql = bool(getattr(decision, "requires_sql", False))
        if plan.get("dependency") in {"postprocess_dependent", "clarification_dependent"}:
            return errors
        if requires_sql and plan.get("tool") not in DATA_TOOLS:
            errors.append({
                "code": "route_prior_tool_mismatch",
                "path": ["tool"],
                "expected": "data tool",
                "actual": plan.get("tool"),
            })
        return errors

    def _implement(self, plan: dict[str, Any], evidence: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
        fixed = _normalize_plan(plan)
        trace = {"steps": [], "artifacts": {}}
        errors: list[dict[str, Any]] = []

        if fixed.get("dependency") == "postprocess_dependent":
            return fixed, errors, trace
        if fixed.get("tool") in {"answer", "open_table", "clarify"}:
            errors.extend(_validate_non_sql(fixed))
            return fixed, errors, trace

        errors.extend(_validate_sql_plan(fixed, evidence))
        if not errors:
            try:
                self.sql_builder.build(fixed)
                trace["artifacts"]["sql_compile_status"] = {"status": "compiled"}
            except Exception as exc:
                errors.append({"code": "sql_compile_failure", "path": ["sql"], "message": str(exc)[:300]})
                trace["artifacts"]["sql_compile_status"] = {"status": "failed", "error": str(exc)[:300]}
        return fixed, errors, trace

    @staticmethod
    def _apply_to_context(ctx, result: RequestPlanResult) -> None:
        ctx.llm_plan = result.guarded_plan or None
        ctx.validated_plan = result.implemented_plan if result.success else None
        ctx.validation_errors = list(result.contract_errors)
        ctx.rejected_llm_edits = []
        ctx.sql_compile_status = _last_sql_compile_status(result.trace)
        ctx.plan_generation_trace = {
            "planning_trace_version": 2,
            "planner_source": result.planner_source,
            "plan_type": result.plan_type,
            "shared_scope": result.shared_scope,
            "subplans": result.subplans,
            "validated_subplans": result.validated_subplans,
            "implemented_subplans": result.implemented_subplans,
            "merge_plan": result.merge_plan,
            "failure_reason": result.failure_reason,
            "regeneration_attempted": bool(result.trace.get("regeneration_attempted")),
            "llm_raw_plan": result.llm_raw_plan,
            "normalized_plan": result.normalized_plan,
            "guarded_plan": result.guarded_plan,
            "accepted_plan": result.accepted_plan or result.implemented_plan,
            "implemented_plan": result.implemented_plan,
            "contract_errors": result.contract_errors,
            "guard_results": list(result.trace.get("guard_results") or []),
            "bounded_slot_coverage": _last_bounded_slot_coverage(result.trace),
            "sql_compile_status": _last_sql_compile_status(result.trace),
            "raw_plan_v1": dict(result.trace.get("raw_plan_v1") or {}),
            "raw_plan_v2": dict(result.trace.get("raw_plan_v2") or {}),
        }


class SingleTaskPlanPipeline(PlanGenerationPipeline):
    """Backward-compatible name for callers that still expect single-task planning."""


def _extract_request_plan(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"plan_type": "single", "shared_scope": {}, "subplans": [], "merge_plan": {}}
    if isinstance(raw.get("subplans"), list):
        subplans = [dict(item) for item in raw.get("subplans") or [] if isinstance(item, dict)]
        plan_type = str(raw.get("plan_type") or ("multi" if len(subplans) > 1 else "single")).strip().lower()
        return {
            "plan_type": plan_type,
            "goal": raw.get("goal") or "",
            "shared_scope": dict(raw.get("shared_scope") or {}),
            "subplans": subplans,
            "merge_plan": dict(raw.get("merge_plan") or {"mode": "sections", "order": [item.get("id") for item in subplans if item.get("id")]}),
            "confidence": raw.get("confidence", 0.0),
        }
    plan = _extract_plan(raw)
    return {
        "plan_type": "single",
        "goal": raw.get("goal") if isinstance(raw, dict) else "",
        "shared_scope": {},
        "subplans": [_normalize_subplan(plan, 0)] if plan else [],
        "merge_plan": {"mode": "sections", "order": ["p1"] if plan else []},
        "confidence": raw.get("confidence", 0.0) if isinstance(raw, dict) else 0.0,
    }


def _extract_plan(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    if isinstance(raw.get("final_plan"), dict):
        return dict(raw["final_plan"])
    if isinstance(raw.get("sql_plan"), dict):
        return dict(raw["sql_plan"])
    if raw.get("tool") in VALID_TOOLS or raw.get("tool") in TOOL_ALIASES:
        return dict(raw)
    return {}


def _normalize_subplan(plan: dict[str, Any], idx: int) -> dict[str, Any]:
    fixed = _normalize_plan(plan)
    fixed["id"] = str(fixed.get("id") or f"p{idx + 1}")
    fixed["question"] = str(fixed.get("question") or "")
    dependency = str(fixed.get("dependency") or "independent").strip().lower()
    fixed["dependency"] = dependency if dependency in VALID_DEPENDENCIES else "independent"
    fixed["depends_on"] = [str(item) for item in list(fixed.get("depends_on") or []) if str(item).strip()]
    metadata = dict(fixed.get("metadata") or {})
    metadata.setdefault("merge_role", "primary" if idx == 0 else "supporting")
    fixed["metadata"] = metadata
    return fixed


def _normalize_plan(plan: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan or {})
    tool = str(fixed.get("tool") or "").strip()
    task_type = str(fixed.get("task_type") or fixed.get("intent") or fixed.get("goal") or "").strip().lower()
    fixed["tool"] = TOOL_ALIASES.get(tool, tool)
    fixed["task_type"] = TASK_ALIASES.get(task_type, task_type)
    fixed.setdefault("intent", fixed.get("task_type"))
    input_obj = dict(fixed.get("input") or {})
    for key in ("tables", "filters", "select", "group_by", "aggregations", "order_by", "limit"):
        if key not in fixed and key in input_obj:
            fixed[key] = input_obj[key]
    fixed.setdefault("tables", [])
    fixed.setdefault("filters", [])
    fixed.setdefault("select", [])
    fixed.setdefault("group_by", [])
    fixed.setdefault("aggregations", [])
    fixed.setdefault("order_by", [])
    fixed.setdefault("metadata", {})
    for key in ("tables", "filters", "select", "group_by", "aggregations", "order_by", "limit", "task_type"):
        if key in fixed:
            input_obj.setdefault(key, fixed.get(key))
    fixed["input"] = input_obj
    return fixed


def _guard_plan(plan: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan or {})
    if fixed.get("tool") not in VALID_TOOLS:
        fixed["tool"] = ""
    if fixed.get("task_type") not in VALID_TASKS:
        fixed["task_type"] = ""
    return fixed


def _validate_sql_plan(plan: dict[str, Any], evidence: dict[str, Any]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if plan.get("tool") not in DATA_TOOLS:
        errors.append({"code": "invalid_tool", "path": ["tool"], "actual": plan.get("tool")})
    if plan.get("task_type") not in SQL_TASKS:
        errors.append({"code": "invalid_task_type", "path": ["task_type"], "actual": plan.get("task_type")})
    if not plan.get("tables"):
        errors.append({"code": "missing_tables", "path": ["tables"]})
    trusted = _normalize_trusted_slots(evidence.get("trusted_slots") or {})
    for expected in list(trusted.get("filters") or []):
        if isinstance(expected, dict) and not _contains_filter(list(plan.get("filters") or []), expected):
            errors.append({"code": "missing_trusted_filter", "path": ["filters"], "expected": expected})
    if plan.get("task_type") == "rank" and not isinstance(plan.get("limit"), int):
        errors.append({"code": "rank_missing_limit", "path": ["limit"]})
    return errors


def _validate_non_sql(plan: dict[str, Any]) -> list[dict[str, Any]]:
    if plan.get("tool") not in {"answer", "open_table", "clarify", "assistant.answer_concept", "assistant.clarify", "assistant.summarize_results", "ui.open_table", "data.lookup_schema"}:
        return [{"code": "invalid_non_sql_tool", "path": ["tool"], "actual": plan.get("tool")}]
    return []


def _validate_request_plan_contract(request_plan: dict[str, Any]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    plan_type = str(request_plan.get("plan_type") or "").strip().lower()
    subplans = list(request_plan.get("subplans") or [])
    if plan_type not in VALID_PLAN_TYPES:
        errors.append({"code": "invalid_plan_type", "path": ["plan_type"], "actual": plan_type})
    if plan_type == "single" and len(subplans) != 1:
        errors.append({"code": "single_subplan_count", "path": ["subplans"], "actual": len(subplans)})
    if plan_type == "multi" and len(subplans) < 2:
        errors.append({"code": "multi_subplan_count", "path": ["subplans"], "actual": len(subplans)})
    ids = [str(item.get("id") or f"p{idx + 1}") for idx, item in enumerate(subplans) if isinstance(item, dict)]
    seen = set(ids)
    if len(seen) != len(ids):
        errors.append({"code": "duplicate_subplan_id", "path": ["subplans"]})
    for idx, item in enumerate(subplans):
        if not isinstance(item, dict):
            errors.append({"code": "invalid_subplan", "path": ["subplans", idx]})
            continue
        dependency = str(item.get("dependency") or "independent").strip().lower()
        if dependency not in VALID_DEPENDENCIES:
            errors.append({"code": "invalid_dependency", "path": ["subplans", idx, "dependency"], "actual": dependency})
        for dep in list(item.get("depends_on") or []):
            if str(dep) not in seen:
                errors.append({"code": "invalid_dependency_id", "path": ["subplans", idx, "depends_on"], "actual": dep})
    return errors


def _flatten_guarded_plan(plan: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan or {})
    input_obj = dict(fixed.get("input") or {})
    for key in ("tables", "filters", "select", "group_by", "aggregations", "order_by", "limit", "task_type"):
        if key in input_obj:
            fixed[key] = input_obj[key]
    if "task_type" not in fixed and fixed.get("intent"):
        fixed["task_type"] = fixed.get("intent")
    return fixed


def _guard_errors(guard_result) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for item in list(getattr(guard_result, "hard_missing", []) or []):
        errors.append({"code": item.get("code") or "hard_missing", "path": [item.get("field") or "plan"], "detail": item})
    for item in list(getattr(guard_result, "conflicts", []) or []):
        errors.append({"code": item.get("code") or "plan_conflict", "path": [item.get("field") or "plan"], "detail": item})
    for item in list(getattr(guard_result, "tool_schema_errors", []) or []):
        errors.append({"code": item.get("code") or "tool_schema_error", "path": [item.get("field") or "tool"], "detail": item})
    if getattr(guard_result, "soft_missing", None) and not errors:
        errors.append({"code": "soft_missing_threshold", "path": ["plan"], "detail": list(guard_result.soft_missing)})
    return errors


def _last_bounded_slot_coverage(trace: dict[str, Any]) -> dict[str, Any]:
    guard_results = list(trace.get("guard_results") or [])
    for item in reversed(guard_results):
        coverage = item.get("bounded_slot_coverage")
        if isinstance(coverage, dict):
            return dict(coverage)
    return {}


def _last_sql_compile_status(trace: dict[str, Any]) -> dict[str, Any]:
    guard_results = list(trace.get("guard_results") or [])
    for item in reversed(guard_results):
        status = item.get("sql_compile_status")
        if isinstance(status, dict):
            return dict(status)
    return {}


def _semantic_ir_to_dict(ir: Any) -> dict[str, Any]:
    if isinstance(ir, dict):
        return dict(ir)
    return {
        "shape": getattr(ir, "shape", ""),
        "tables": list(getattr(ir, "tables", None) or []),
        "constraints": list(getattr(ir, "constraints", None) or []),
        "select": list(getattr(ir, "select", None) or []),
        "group_by": list(getattr(ir, "group_by", None) or []),
        "aggregations": list(getattr(ir, "aggregations", None) or []),
        "order_by": list(getattr(ir, "order_by", None) or []),
        "compare_contract": dict(getattr(ir, "compare_contract", None) or {}),
    }


def _normalize_trusted_slots(value: dict[str, Any]) -> dict[str, Any]:
    slots = dict(value or {})
    filters = list(slots.get("filters") or slots.get("trusted_filters") or [])
    tables = list(slots.get("tables") or slots.get("trusted_tables") or [])
    compare_contract = dict(slots.get("compare_contract") or {})
    return {
        **slots,
        "tables": tables,
        "filters": [dict(item) for item in filters if isinstance(item, dict)],
        "compare_contract": compare_contract,
    }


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


def _failure_reason(errors: list[dict[str, Any]]) -> str:
    if not errors:
        return ""
    if any(error.get("code") == "adapter_error" for error in errors):
        return "adapter_error"
    if any(error.get("code") == "no_plan" for error in errors):
        return "no_plan"
    if any(error.get("code") == "route_prior_tool_mismatch" for error in errors):
        return "route_prior_tool_mismatch"
    if any(error.get("code") == "sql_compile_failure" for error in errors):
        return "sql_compile_failure"
    return "contract_error"


_SYSTEM_PROMPT = """You are the planner for an RNAi database assistant.
Return ONLY JSON:
{
  "plan_type": "single|multi",
  "goal": "list|count|rank|compare|distribution|lookup|explain|navigate|clarify",
  "shared_scope": {"tables": [], "filters": [], "entities": [], "constraints": []},
  "subplans": [
  {
    "id": "p1",
    "question": "sub-task text",
    "dependency": "independent|shared_scope|result_dependent|postprocess_dependent|comparison_dependent|clarification_dependent",
    "depends_on": [],
    "tool": "data.query_records|data.aggregate_records|data.compare_records|data.lookup_schema|assistant.answer_concept|assistant.clarify|assistant.summarize_results|ui.open_table",
    "intent": "list|count|rank|compare|distribution|lookup|explain|navigate|clarify",
    "input": {
      "tables": [],
      "filters": [],
      "select": [],
      "group_by": [],
      "aggregations": [],
      "order_by": [],
      "limit": 50
    },
    "evidence_refs": [],
    "metadata": {"merge_role": "primary|supporting|comparison|postprocess"}
  }
  ],
  "merge_plan": {"mode": "sections|comparison_table|combined_summary|postprocess", "order": ["p1"]},
  "confidence": 0.0
}
Use plan_type=single with exactly one subplan for one task. Use plan_type=multi with multiple subplans for compound requests.
Preserve trusted_slots.filters explicitly in data tool input.filters. Do not rely on backend repair.
If a trusted slot conflicts with the user request, return assistant.clarify with explicit conflict reason.
result_dependent subplans only declare depends_on; do not invent previous results.
Do not generate SQL text."""
