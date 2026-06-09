"""Plan generation pipeline for production assistant flow."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from runtime_env import get_llm_runtime_settings

from .deepseek_http_client import post_chat_completions
from .sql_builder import SqlBuilder


VALID_TOOLS = {"sql_query", "answer", "open_table", "clarify"}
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
DEFAULT_SELECT = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]


@dataclass
class SingleTaskPlanResult:
    success: bool
    failure_reason: str = ""
    planner_source: str = "prototype_v1"
    recovery_source: str = ""
    llm_raw: dict[str, Any] = field(default_factory=dict)
    llm_raw_plan: dict[str, Any] = field(default_factory=dict)
    normalized_plan: dict[str, Any] = field(default_factory=dict)
    guarded_plan: dict[str, Any] = field(default_factory=dict)
    implemented_plan: dict[str, Any] = field(default_factory=dict)
    contract_errors: list[dict[str, Any]] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)


@dataclass
class RequestPlanResult(SingleTaskPlanResult):
    plan_type: str = "single"
    shared_scope: dict[str, Any] = field(default_factory=dict)
    subplans: list[dict[str, Any]] = field(default_factory=list)
    implemented_subplans: list[dict[str, Any]] = field(default_factory=list)
    merge_plan: dict[str, Any] = field(default_factory=dict)


class PlanGenerationPipeline:
    """Generate and implement single- or multi-task request plans."""

    def __init__(
        self,
        *,
        llm_adapter: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        sql_builder: SqlBuilder | None = None,
    ):
        self.llm_adapter = llm_adapter or self._live_llm_adapter
        self.sql_builder = sql_builder or SqlBuilder()

    def run(self, ctx, hints: dict[str, Any] | None = None) -> RequestPlanResult:
        hints = dict(hints or {})
        evidence = self._build_evidence(ctx, hints)
        raw = self.llm_adapter({
            "query": ctx.query,
            "evidence": evidence,
        })
        request_plan = _extract_request_plan(raw)
        raw_plan = _extract_plan(raw)
        errors = _validate_request_plan_contract(request_plan)
        adapter_error = raw.get("error") if isinstance(raw, dict) else None
        if adapter_error:
            errors.insert(0, {"code": "adapter_error", "path": ["llm"], "message": str(adapter_error)})

        implemented_subplans: list[dict[str, Any]] = []
        normalized_subplans: list[dict[str, Any]] = []
        guarded_subplans: list[dict[str, Any]] = []
        recovery_sources: list[str] = []
        trace: dict[str, Any] = {"evidence": evidence, "subplan_traces": []}

        for idx, subplan in enumerate(request_plan.get("subplans") or []):
            normalized = _normalize_subplan(subplan, idx)
            guarded = _guard_plan(normalized)
            normalized_subplans.append(normalized)
            guarded_subplans.append(guarded)
            sub_errors = self._validate_route(ctx, guarded)
            if not sub_errors:
                implemented, implement_errors, sub_trace = self._implement(guarded, evidence)
                sub_errors.extend(implement_errors)
                trace["subplan_traces"].append({"id": guarded.get("id"), **sub_trace})
            else:
                implemented = {}
            if sub_errors:
                for error in sub_errors:
                    errors.append({**error, "subplan_id": guarded.get("id")})
            implemented_subplans.append(implemented)
            recovery_sources.append(_recovery_source(subplan, implemented, evidence) if implemented else "")

        if not request_plan.get("subplans") and not errors:
            errors.append({"code": "no_plan", "path": ["plan"], "message": "LLM returned no extractable plan."})

        implemented_plan = implemented_subplans[0] if implemented_subplans else {}
        guarded_plan = guarded_subplans[0] if guarded_subplans else {}
        normalized_plan = normalized_subplans[0] if normalized_subplans else {}
        result = RequestPlanResult(
            success=not errors,
            failure_reason=_failure_reason(errors),
            llm_raw=raw if isinstance(raw, dict) else {},
            llm_raw_plan=raw_plan,
            normalized_plan=normalized_plan,
            guarded_plan=guarded_plan,
            implemented_plan=implemented_plan,
            contract_errors=errors,
            recovery_source=_merge_recovery_sources(recovery_sources),
            trace=trace,
            plan_type=request_plan.get("plan_type") or "single",
            shared_scope=dict(request_plan.get("shared_scope") or {}),
            subplans=[dict(item) for item in request_plan.get("subplans") or []],
            implemented_subplans=[dict(item) for item in implemented_subplans if item],
            merge_plan=dict(request_plan.get("merge_plan") or {}),
        )
        self._apply_to_context(ctx, result)
        return result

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
        if requires_sql and plan.get("tool") != "sql_query":
            errors.append({
                "code": "route_prior_tool_mismatch",
                "path": ["tool"],
                "expected": "sql_query",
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

        fixed = _apply_trusted_constraints(fixed, evidence)
        fixed = _resolve_scope(fixed, evidence)
        fixed = _resolve_shape_fields(fixed, evidence)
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
        ctx.sql_compile_status = dict((result.trace.get("artifacts") or {}).get("sql_compile_status") or {})
        ctx.plan_generation_trace = {
            "planner_source": result.planner_source,
            "plan_type": result.plan_type,
            "shared_scope": result.shared_scope,
            "subplans": result.subplans,
            "implemented_subplans": result.implemented_subplans,
            "merge_plan": result.merge_plan,
            "recovery_source": result.recovery_source,
            "failure_reason": result.failure_reason,
            "llm_raw_plan": result.llm_raw_plan,
            "normalized_plan": result.normalized_plan,
            "guarded_plan": result.guarded_plan,
            "implemented_plan": result.implemented_plan,
            "contract_errors": result.contract_errors,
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
    task_type = str(fixed.get("task_type") or fixed.get("goal") or "").strip().lower()
    fixed["tool"] = TOOL_ALIASES.get(tool, tool)
    fixed["task_type"] = TASK_ALIASES.get(task_type, task_type)
    fixed.setdefault("tables", [])
    fixed.setdefault("filters", [])
    fixed.setdefault("select", [])
    fixed.setdefault("group_by", [])
    fixed.setdefault("aggregations", [])
    fixed.setdefault("order_by", [])
    fixed.setdefault("metadata", {})
    return fixed


def _guard_plan(plan: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan or {})
    if fixed.get("tool") not in VALID_TOOLS:
        fixed["tool"] = ""
    if fixed.get("task_type") not in VALID_TASKS:
        fixed["task_type"] = ""
    return fixed


def _apply_trusted_constraints(plan: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan)
    trusted = _normalize_trusted_slots(evidence.get("trusted_slots") or {})
    tables = [str(item).strip().lower() for item in list(trusted.get("tables") or []) if str(item).strip()]
    if tables and not fixed.get("tables"):
        fixed["tables"] = tables
    merged = [dict(item) for item in list(fixed.get("filters") or []) if isinstance(item, dict)]
    for item in list(trusted.get("filters") or []):
        if isinstance(item, dict) and not _contains_filter(merged, item):
            merged.append(dict(item))
    fixed["filters"] = merged
    metadata = dict(fixed.get("metadata") or {})
    metadata["trusted_constraints"] = {
        "tables": tables,
        "filters": [dict(item) for item in list(trusted.get("filters") or []) if isinstance(item, dict)],
        "compare_contract": dict(trusted.get("compare_contract") or {}),
    }
    fixed["metadata"] = metadata
    return fixed


def _resolve_scope(plan: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan)
    semantic_ir = evidence.get("semantic_ir") or {}
    if fixed.get("tool") == "sql_query" and not fixed.get("tables"):
        fixed["tables"] = [str(item).strip().lower() for item in list(semantic_ir.get("tables") or []) if str(item).strip()]
    return fixed


def _resolve_shape_fields(plan: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(plan)
    semantic_ir = evidence.get("semantic_ir") or {}
    if not fixed.get("task_type") and semantic_ir.get("shape"):
        fixed["task_type"] = semantic_ir.get("shape")
    task_type = fixed.get("task_type")
    if task_type in {"list", "lookup"} and not fixed.get("select"):
        fixed["select"] = list(semantic_ir.get("select") or []) or list(DEFAULT_SELECT)
    if task_type in {"rank", "distribution"}:
        if not fixed.get("group_by"):
            fixed["group_by"] = list(semantic_ir.get("group_by") or []) or list(fixed.get("select") or [])[:1] or ["Target Gene"]
        if not fixed.get("aggregations"):
            fixed["aggregations"] = [{"function": "COUNT", "column": "*", "alias": "count"}]
        if not fixed.get("order_by"):
            fixed["order_by"] = [{"column": fixed["aggregations"][0].get("alias") or "count", "direction": "DESC"}]
        if task_type == "rank" and not isinstance(fixed.get("limit"), int):
            fixed["limit"] = 5
    if task_type == "count":
        fixed["aggregations"] = fixed.get("aggregations") or [{"function": "COUNT", "column": "*", "alias": "count"}]
        fixed["limit"] = 1
    if task_type == "compare":
        contract = (fixed.get("metadata") or {}).get("compare_contract") or semantic_ir.get("compare_contract") or {}
        if contract:
            metadata = dict(fixed.get("metadata") or {})
            metadata["compare_contract"] = dict(contract)
            fixed["metadata"] = metadata
            axis = contract.get("compare_axis")
            if axis:
                fixed.setdefault("select", [axis])
                fixed.setdefault("group_by", [axis])
    if fixed.get("tool") == "sql_query" and not isinstance(fixed.get("limit"), int) and task_type in {"list", "lookup"}:
        fixed["limit"] = 50
    return fixed


def _validate_sql_plan(plan: dict[str, Any], evidence: dict[str, Any]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if plan.get("tool") != "sql_query":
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
    if plan.get("tool") not in {"answer", "open_table", "clarify"}:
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


def _recovery_source(raw_plan: dict[str, Any], implemented_plan: dict[str, Any], evidence: dict[str, Any]) -> str:
    if not raw_plan:
        return "evidence_only"
    for key in ("tool", "task_type", "tables", "select", "group_by", "aggregations", "order_by"):
        if not raw_plan.get(key) and implemented_plan.get(key):
            return "mixed"
    trusted = list((evidence.get("trusted_slots") or {}).get("filters") or [])
    if trusted and not all(_contains_filter(list(raw_plan.get("filters") or []), item) for item in trusted if isinstance(item, dict)):
        return "mixed"
    if _normalize_plan(raw_plan) != raw_plan:
        return "guard_recovery"
    return "raw_plan"


def _merge_recovery_sources(values: list[str]) -> str:
    clean = [item for item in values if item]
    if not clean:
        return ""
    if len(set(clean)) == 1:
        return clean[0]
    return "mixed"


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
    "tool": "sql_query|answer|open_table|clarify",
    "task_type": "list|count|rank|compare|distribution|lookup|explain|navigate|clarify",
    "tables": [],
    "filters": [],
    "select": [],
    "group_by": [],
    "aggregations": [],
    "order_by": [],
    "limit": 50,
    "metadata": {"merge_role": "primary|supporting|comparison|postprocess"}
  }
  ],
  "merge_plan": {"mode": "sections|comparison_table|combined_summary|postprocess", "order": ["p1"]},
  "confidence": 0.0
}
Use plan_type=single with exactly one subplan for one task. Use plan_type=multi with multiple subplans for compound requests.
Preserve trusted_slots.filters exactly for SQL plans. result_dependent subplans only declare depends_on; do not invent previous results.
Do not generate SQL text."""
