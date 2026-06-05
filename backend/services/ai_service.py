"""Hybrid RAG orchestrator for the RNAi database assistant.
Multi-task pipeline:
  user message → multi-task gate → decompose → build skeletons →
  schedule → execute → collect results → unified synthesize → frontend
"""
from __future__ import annotations
import json
import os
import re
import logging
import traceback
import time
from functools import lru_cache
from pathlib import Path
import requests
from runtime_env import load_backend_env
from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL
from .capability_router import CapabilityRouter, _has_navigation_language, _has_sql_data_action, _is_response_contract_data_request
from .deepseek_http_client import post_chat_completions
from .hybrid_retriever import HybridRetriever, IntentRoute
from .ai_indexes._common import normalize_text
from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_query_pattern_index,
    get_shared_schema_index,
    get_shared_value_index,
)
from .plan_validator import PlanValidator, ValidationError
from .pending_clarification_store import PendingClarificationStore
from .answer_summarizer import AnswerSummarizer
from .response_synthesizer import ResponseSynthesizer
from .error_recovery_advisor import correction_response, build_database_context
from .result_normalizer import ResultNormalizer
from .tool_executor import ToolExecutor
from .multi_task_decomposer import MultiTaskDecomposer
from .subtask_scheduler import MultiTaskContext, SubTaskScheduler
from .plan_skeleton_builder import PlanSkeletonBuilder
from .trusted_slot_binder import TrustedSlotBinder
from .gene_extractor import GeneExtractor
from .llm_plan_generator import LlmPlanGenerator
from .cross_validator import CrossValidator
from .slot_validator import SlotValidator
from .empty_result_recovery import EmptyResultRecovery
from .pipeline_context import PipelineContext
from .ai_indexes.shared import get_shared_gene_index
from .analytic_intent import AnalyticIntentResolver
from .filter_contract import missing_filters
load_backend_env()
_retriever = None
_validator = None
_executor = None
_synthesizer = None
_followup_summarizer = None
_pending_store = PendingClarificationStore()
log = logging.getLogger(__name__)
_skeleton_builder = None
_multi_task_decomposer = None
_subtask_scheduler = None
_result_normalizer = None
_capability_router = CapabilityRouter()
_slot_binder = TrustedSlotBinder()
_analytic_intent_resolver = AnalyticIntentResolver()
_gene_extractor = None
_llm_plan_gen = None
_cross_validator = None
_slot_validator = None
_empty_recovery = None
_error_recovery_advisor = None
_HELP_DOC_PATH = Path(__file__).resolve().parents[2] / "public" / "RAGdictionary" / "text-to-structure.md"
_LLM_REQUEST_TIMEOUT_SECONDS = 30
def compact_text(text: str | None) -> str:
    return normalize_text(text).replace(" ", "")
def _new_timings() -> dict[str, float]:
    return {
        "route": 0.0,
        "retrieval": 0.0,
        "db": 0.0,
        "llm": 0.0,
        "synthesis": 0.0,
        "followup_llm": 0.0,
        "summary_llm": 0.0,
    }
def _record_timing(timings: dict[str, float] | None, stage: str, start: float) -> None:
    if timings is None:
        return
    timings[stage] = round(timings.get(stage, 0.0) + (time.perf_counter() - start) * 1000, 2)
def _attach_timings(response: dict, timings: dict[str, float] | None, total_start: float | None = None) -> dict:
    if timings is None:
        return response
    response.setdefault("metadata", {})
    response["metadata"]["timings_ms"] = {stage: round(value, 2) for stage, value in timings.items()}
    if total_start is not None:
        response["metadata"]["total_agent_ms"] = round((time.perf_counter() - total_start) * 1000, 2)
    return response


def _plan_summary_from_plan(plan: dict | None) -> dict:
    if not isinstance(plan, dict):
        return {}
    summary: dict = {}
    for key in ("tool", "task_type", "limit"):
        value = plan.get(key)
        if value not in (None, ""):
            summary[key] = value
    tables = [str(item).strip() for item in (plan.get("tables") or []) if str(item).strip()]
    if tables:
        summary["tables"] = tables
    filters = [dict(item) for item in (plan.get("filters") or []) if isinstance(item, dict)]
    if filters:
        summary["filters"] = filters
    select = [str(item).strip() for item in (plan.get("select") or []) if str(item).strip()]
    if select:
        summary["select"] = select
    group_by = [str(item).strip() for item in (plan.get("group_by") or []) if str(item).strip()]
    if group_by:
        summary["group_by"] = group_by
    order_by = [dict(item) for item in (plan.get("order_by") or []) if isinstance(item, dict)]
    if order_by:
        summary["order_by"] = order_by
    aggregations = [dict(item) for item in (plan.get("aggregations") or []) if isinstance(item, dict)]
    if aggregations:
        summary["aggregations"] = aggregations
    metadata = plan.get("metadata") or {}
    if isinstance(metadata, dict):
        for key in ("answer_mode", "capability", "capability_reason", "planner_fallback"):
            value = metadata.get(key)
            if value not in (None, ""):
                summary[key] = value
        compare_contract = metadata.get("compare_contract")
        if compare_contract:
            summary["compare_contract"] = dict(compare_contract)
    return summary


def _semantic_ir_summary(semantic_ir) -> dict:
    if semantic_ir is None:
        return {}
    if isinstance(semantic_ir, dict):
        return dict(semantic_ir)
    summary: dict = {}
    for key in ("route", "shape", "scope_policy", "output_mode"):
        value = getattr(semantic_ir, key, None)
        if value not in (None, ""):
            summary[key] = value
    for key in ("tables", "select", "group_by", "order_by", "aggregations", "constraints", "negative_constraints", "blocking_slots"):
        value = getattr(semantic_ir, key, None)
        if value:
            summary[key] = list(value)
    compare_contract = getattr(semantic_ir, "compare_contract", None)
    if compare_contract:
        summary["compare_contract"] = dict(compare_contract)
    diagnostics = getattr(semantic_ir, "diagnostics", None)
    if diagnostics:
        summary["diagnostics"] = dict(diagnostics)
    return summary


def _capability_summary(capability_decision) -> dict:
    if capability_decision is None:
        return {}
    if isinstance(capability_decision, dict):
        getter = capability_decision.get
    else:
        getter = lambda key, default=None: getattr(capability_decision, key, default)
    return {
        "capability": getter("capability", ""),
        "reason": getter("reason", ""),
        "confidence": getter("confidence", None),
        "requires_sql": bool(getter("requires_sql", False)),
        "tables": list(getter("tables", None) or []),
        "evidence": list(getter("evidence", None) or []),
    }


def _trusted_constraints_from_bound(bound) -> dict:
    if bound is None:
        return {}
    if hasattr(bound, "to_metadata"):
        meta = bound.to_metadata()
    else:
        meta = {}
    constraints = {
        "tables": list(meta.get("tables") or getattr(bound, "tables", None) or []),
        "filters": list(meta.get("filters") or getattr(bound, "filters", None) or []),
        "species": list(meta.get("species") or []),
        "slots": list(meta.get("slots") or []),
    }
    return {key: value for key, value in constraints.items() if value}


def _tool_for_route(capability: str | None) -> str | None:
    return {
        "database_query": "sql_query",
        "concept_answer": "answer",
        "product_help": "answer",
        "frontend_navigation": "open_table",
        "ambiguous_capability": "clarify",
    }.get(str(capability or ""))


def _has_blocking_sql_action(query: str) -> bool:
    lowered = str(query or "").lower()
    if re.search(r"\bwithout\s+(querying|using|searching)\s+(records|record|database|data)\b", lowered):
        return False
    if re.search(r"\bdo\s+not\s+(query|use|search)\s+(records|record|database|data)\b", lowered):
        return False
    if _is_response_contract_data_request(query):
        return True
    return _has_sql_data_action(query)


def _plan_transaction_errors(ctx: PipelineContext) -> list[dict]:
    errors: list[dict] = []
    route_capability = (ctx.route_prior or {}).get("capability")
    expected_tool = _tool_for_route(route_capability)
    actual_tool = (ctx.llm_plan or {}).get("tool")
    if expected_tool and actual_tool and expected_tool != actual_tool:
        # Treat concept-vs-database conflicts as repairable. Navigation/help are
        # allowed to remain hard-prior decisions elsewhere.
        errors.append({
            "type": "plan_conflict",
            "field": "tool",
            "expected": expected_tool,
            "actual": actual_tool,
            "route_prior": route_capability,
        })
    raw_plan_filters = (ctx.llm_plan or {}).get("filters")
    raw_trusted_filters = (ctx.trusted_constraints or {}).get("filters")
    plan_filters = list(raw_plan_filters) if isinstance(raw_plan_filters, list) else []
    trusted_filters = list(raw_trusted_filters) if isinstance(raw_trusted_filters, list) else []
    missing = missing_filters(trusted_filters, plan_filters)
    if missing:
        errors.append({
            "type": "missing_trusted_constraint",
            "field": "filters",
            "missing": missing,
            "repair_required": True,
        })
    metadata = (ctx.llm_plan or {}).get("metadata") or {}
    evidence = metadata.get("evidence") or []
    if actual_tool == "sql_query" and not evidence:
        errors.append({
            "type": "missing_plan_evidence",
            "field": "evidence",
            "repair_required": False,
        })
    return errors


def _validation_error_response(query: str, ctx: PipelineContext, timings: dict | None, reason: str) -> dict:
    response = _response_pipeline_metadata(
        response={
            "intent": "chat_qa",
            "mode": "error",
            "content": "I could not produce a validated database plan for this request.",
            "markdown": "I could not produce a validated database plan for this request.",
            "sources": [],
            "retry_query": query,
            "error_code": "validation_error",
            "metadata": {
                "answer_mode": "validation_error",
                "reason": reason,
            },
        },
        last_stage="plan_validation",
        status="error",
        reason=reason,
        ctx=ctx,
        plan_summary=_plan_summary_from_plan(ctx.validated_plan or ctx.repaired_plan or ctx.llm_plan),
    )
    return _attach_timings(response, timings)


def _response_pipeline_metadata(
    *,
    response: dict,
    last_stage: str,
    status: str,
    reason: str | None = None,
    capability_decision=None,
    ctx: PipelineContext | None = None,
    plan_summary: dict | None = None,
) -> dict:
    meta = dict(response.get("metadata") or {})
    if "answer_mode" not in meta and response.get("mode"):
        meta["answer_mode"] = response.get("mode")
    trace = dict(meta.get("pipeline_trace") or {})
    trace.update({
        "last_stage": last_stage,
        "execution_status": status,
    })
    if reason:
        trace["failure_reason"] = reason
    if capability_decision is not None:
        capability = _capability_summary(capability_decision)
        trace["capability_decision"] = capability
        meta.setdefault("capability", capability.get("capability", ""))
        meta.setdefault("capability_reason", capability.get("reason", ""))
        meta.setdefault("requires_sql", bool(capability.get("requires_sql", False)))
    if ctx is not None:
        slot_fixes = list(getattr(ctx, "slot_fixes", None) or [])
        if getattr(ctx, "bound", None) is not None and hasattr(ctx.bound, "to_metadata"):
            trace["bound_slots"] = ctx.bound.to_metadata()
            meta.setdefault("bound_slots", ctx.bound.to_metadata())
        else:
            trace["bound_slots"] = {}
        trace["semantic_ir"] = _semantic_ir_summary(getattr(ctx, "semantic_ir", None))
        trace["llm_plan"] = _plan_summary_from_plan(getattr(ctx, "llm_plan", None))
        trace["validated_plan"] = _plan_summary_from_plan(getattr(ctx, "validated_plan", None))
        trace["slot_fixes"] = slot_fixes
        trace["planner_errors"] = list(getattr(ctx, "llm_plan_errors", None) or [])
        trace["route_prior"] = dict(getattr(ctx, "route_prior", None) or {})
        trace["trusted_constraints"] = dict(getattr(ctx, "trusted_constraints", None) or {})
        trace["validation_errors"] = list(getattr(ctx, "validation_errors", None) or [])
        trace["repair_attempted"] = bool(getattr(ctx, "repair_attempted", False))
        trace["repair_status"] = getattr(ctx, "repair_status", "") or ""
        trace["repaired_plan"] = _plan_summary_from_plan(getattr(ctx, "repaired_plan", None))
        trace["rejected_llm_edits"] = list(getattr(ctx, "rejected_llm_edits", None) or [])
        trace["llm_plan_raw"] = getattr(ctx, "llm_plan", None) or {}
        trace["sql_compile_status"] = dict(getattr(ctx, "sql_compile_status", None) or {})
        if not plan_summary:
            plan_summary = _plan_summary_from_plan(getattr(ctx, "validated_plan", None)) or _plan_summary_from_plan(getattr(ctx, "llm_plan", None))
            if not plan_summary and getattr(ctx, "bound", None) is not None:
                plan_summary = {
                    "tool": "sql_query" if getattr(capability_decision, "requires_sql", False) else "answer",
                    "task_type": getattr(getattr(ctx, "semantic_ir", None), "shape", "") or getattr(capability_decision, "capability", ""),
                    "tables": list(getattr(ctx.bound, "tables", None) or []),
                    "filters": list(getattr(ctx.bound, "filters", None) or []),
                }
        meta["slot_fixes"] = slot_fixes
        meta["slot_fixes_state"] = "fixes_applied" if slot_fixes else "no_fix_needed"
        meta["route_prior"] = trace["route_prior"]
        meta["trusted_constraints"] = trace["trusted_constraints"]
        meta["validation_errors"] = trace["validation_errors"]
        meta["repair_attempted"] = trace["repair_attempted"]
        meta["repair_status"] = trace["repair_status"]
        meta["repaired_plan"] = trace["repaired_plan"]
        meta["validated_plan"] = trace["validated_plan"]
        meta["sql_compile_status"] = trace["sql_compile_status"]
    else:
        trace["bound_slots"] = {}
        trace["semantic_ir"] = {}
        trace["llm_plan"] = {}
        trace["validated_plan"] = {}
        trace["slot_fixes"] = list(meta.get("slot_fixes") or [])
        trace.setdefault("route_prior", {})
        trace.setdefault("trusted_constraints", {})
        trace.setdefault("validation_errors", [])
        trace.setdefault("repair_attempted", False)
        trace.setdefault("repair_status", "")
        trace.setdefault("repaired_plan", {})
        trace.setdefault("rejected_llm_edits", [])
        trace.setdefault("llm_plan_raw", {})
        trace.setdefault("sql_compile_status", {})
        meta.setdefault("slot_fixes_state", "not_run")
    if plan_summary is not None:
        meta["plan_summary"] = plan_summary
        trace["plan_summary"] = plan_summary
    meta.setdefault("slot_fixes", [])
    meta["final_answer_mode"] = meta.get("answer_mode") or response.get("mode")
    meta["pipeline_trace"] = trace
    response["metadata"] = meta
    return response
_PRODUCT_HELP_TERMS = (
    "\u5982\u4f55\u68c0\u7d22\u6570\u636e",
    "\u5982\u4f55\u4e0b\u8f7d\u6570\u636e",
    "\u68c0\u7d22\u6570\u636e",
    "\u4e0b\u8f7d\u6570\u636e",
    "\u4e0b\u8f7d",
    "\u5bfc\u51fa",
    "\u641c\u7d22",
    "\u6d4f\u89c8",
    "\u5e2e\u52a9",
    "\u4f7f\u7528\u8bf4\u660e",
    "how to search",
    "how to download",
    "search data",
    "download data",
    "export",
    "browse",
    "help",
    "usage",
    "\u600e\u4e48\u4e0b\u8f7d",
    "\u4e0b\u8f7d\u65b9\u5f0f",
    "\u5bfc\u51fa\u65b9\u5f0f",
    "\u5bfc\u51fa\u7ed3\u679c",
    "csv",
    "xlsx",
    "\u683c\u5f0f",
    "\u5168\u90e8",
    "\u6ca1\u6709\u7ed3\u679c",
    "\u7b5b\u9009\u540e\u6ca1\u6709\u7ed3\u679c",
    "\u7ed3\u679c\u5f88\u591a",
    "\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
    "\u54ea\u4e9b\u95ee\u9898\u9700\u8981\u6211\u8fdb\u4e00\u6b65\u8bf4\u660e",
)
_help_reference_cache: str | None = None

def _load_help_reference() -> str:
    global _help_reference_cache
    if _help_reference_cache is not None:
        return _help_reference_cache
    if not _HELP_DOC_PATH.exists():
        _help_reference_cache = ""
        return ""
    try:
        _help_reference_cache = _HELP_DOC_PATH.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        _help_reference_cache = ""
    return _help_reference_cache
def _is_product_help_query(query: str) -> bool:
    query_norm = compact_text(query)
    if not query_norm:
        return False
    if _has_navigation_language(query):
        return False
    return any(compact_text(term) in query_norm for term in _PRODUCT_HELP_TERMS)
def _fallback_plan(query: str) -> dict | None:
    lowered = query.lower()
    count_intents = ("how many", "count", "数量", "多少")
    if not any(token in lowered for token in count_intents):
        return None
    table = next((name for name in ("sigs", "higs", "migs", "vigs", "others") if name in lowered), None)
    if not table:
        return None
    return {
        "tool": "sql_query",
        "tables": [table],
        "filters": [],
        "select": [],
        "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
        "group_by": [],
        "order_by": [],
        "limit": 1,
    }
def _is_continue_query(query: str) -> bool:
    normalized = re.sub(r"\s+", "", str(query or "").strip().lower())
    return normalized in {"继续", "continue", "goon", "proceed", "next"} or normalized.endswith("继续")
def _match_clarification_choice(query: str, pending) -> dict | None:
    query_norm = re.sub(r"\s+", "", str(query or "").strip().lower())
    options = pending.get("options", []) if isinstance(pending, dict) else getattr(pending, "options", [])
    candidates = pending.get("candidates", []) if isinstance(pending, dict) else getattr(pending, "candidates", [])
    for candidate in [*options, *candidates]:
        terms = [candidate.get("label"), candidate.get("value"), *(candidate.get("aliases") or [])]
        for term in terms:
            term_norm = re.sub(r"\s+", "", str(term or "").strip().lower())
            if term_norm and term_norm in query_norm:
                return candidate
    return None
def _pending_message(pending) -> str:
    candidates = pending.get("candidates", []) if isinstance(pending, dict) else pending.candidates
    options = [candidate.get("label") or candidate.get("value") for candidate in candidates[:3]]
    if options:
        return "我识别到多个可能的目标害虫，请选择一个：" + " / ".join(options) + "。"
    return "请补充一个必要条件，以便继续查询。"
def _clarification_options_from_candidates(candidates: list[dict] | None) -> list[dict]:
    options = []
    for candidate in candidates or []:
        label = candidate.get("label") or candidate.get("value")
        value = candidate.get("value") or candidate.get("label")
        if not label or not value:
            continue
        options.append({
            "label": str(label),
            "value": str(value),
            "aliases": list(candidate.get("aliases") or []),
        })
    return options
def _capability_clarification_options() -> list[dict]:
    return [
        {
            "label": "Conceptual explanation",
            "value": "concept_answer",
            "aliases": ["concept", "conceptual", "explanation", "answer"],
        },
        {
            "label": "Database query",
            "value": "database_query",
            "aliases": ["database", "query", "sql", "data"],
        },
    ]
def _capability_clarification_response(reason: str, options: list[dict]) -> dict:
    message = "Please clarify whether you want a conceptual explanation or a database query."
    return {
        "intent": "chat_qa",
        "mode": "clarify",
        "content": message,
        "markdown": message,
        "sources": [],
        "clarification_needed": True,
        "clarification_reason": reason,
        "clarification_type": "capability",
        "clarification_options": options,
    }
def _build_suggestion_groups(candidates):
    """Build suggestion groups from clarification candidates.
    Each group contains a label (the clarification option) and 2-3 related
    suggestion strings drawn from the candidate's aliases.
    """
    groups = []
    for candidate in candidates or []:
        label = candidate.get("label") or candidate.get("value", "")
        aliases = [a for a in (candidate.get("aliases") or []) if a and a != label]
        suggestions = aliases[:3] if aliases else [label]
        groups.append({"label": str(label), "suggestions": [str(s) for s in suggestions]})
    return groups
def _api_config():
    return (
        DEEPSEEK_API_KEY or os.environ.get("OPENAI_API_KEY"),
        DEEPSEEK_API_BASE,
        DEEPSEEK_MODEL,
    )
def _intent_for_decision(decision) -> IntentRoute:
    mapping = {
        "product_help": IntentRoute.HELP,
        "concept_answer": IntentRoute.ANSWER,
        "frontend_navigation": IntentRoute.NAVIGATE,
        "database_query": IntentRoute.QUERY,
        "ambiguous_capability": IntentRoute.ANSWER,
    }
    return mapping.get(getattr(decision, "capability", ""), IntentRoute.ANSWER)
def _get_followup_summarizer() -> AnswerSummarizer:
    global _followup_summarizer
    _followup_summarizer = _followup_summarizer or AnswerSummarizer()
    return _followup_summarizer
def _attach_followup_questions(response: dict, question: str, context: dict | None = None) -> dict:
    if response.get("clarification_needed") or response.get("mode") == "clarify":
        return response
    metadata = response.setdefault("metadata", {})
    followup_policy = metadata.get("followup_policy")
    if followup_policy == "skipped" or response.get("mode") == "sql_result" or metadata.get("answer_mode") in {"sql_result", "multi_sql_result"}:
        response.setdefault("followup_questions", [])
        metadata["followup_policy"] = "skipped"
        metadata["followup_llm"] = "skipped"
        return response
    if response.get("followup_questions"):
        return response
    payload = {
        "question": question,
        "answer": response.get("markdown") or response.get("content") or response.get("answer") or "",
        "intent": response.get("intent"),
        "mode": response.get("mode"),
        "metadata": response.get("metadata", {}),
    }
    if context:
        payload["context"] = context
    result = _get_followup_summarizer().generate_followup_questions(payload)
    if result.get("followup_questions"):
        response["followup_questions"] = result["followup_questions"]
    return response

def _fallback_sql_plan_from_skeleton(query: str, hints: dict, skeleton_builder, ctx: PipelineContext) -> dict | None:
    try:
        skeleton = skeleton_builder.build(query, hints, ctx=ctx)
        plan = skeleton.to_plan_dict()
    except Exception:
        log.warning("[ai_service] deterministic fallback plan failed", exc_info=True)
        return None
    if plan.get("tool") not in {"sql_query", "answer"}:
        return None
    metadata = dict(plan.get("metadata") or {})
    metadata["planner_fallback"] = "deterministic_skeleton"
    metadata["planner_errors"] = list(ctx.llm_plan_errors or [])
    plan["metadata"] = metadata
    return plan

def _call_answer_llm(query: str, context: dict) -> str:
    key, base, model = _api_config()
    if not key:
        raise ValueError("API Key not configured.")
    response = post_chat_completions(
        base_url=base,
        api_key=key,
        payload={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You answer conceptual questions about the RNAi pesticide database. "
                        "Use the provided context and general domain knowledge. "
                        "Return a concise Markdown answer. Do not mention internal planning or SQL."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Question: {query}\n\nContext: {json.dumps(context, ensure_ascii=False)}",
                },
            ],
            "temperature": 0.2,
        },
        timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()
def _components():
    global _retriever, _validator, _executor, _synthesizer, _skeleton_builder, _multi_task_decomposer, _subtask_scheduler, _result_normalizer, _gene_extractor, _llm_plan_gen, _cross_validator, _slot_validator, _empty_recovery
    schema_index = get_shared_schema_index()
    entity_index = get_shared_entity_index()
    value_index = get_shared_value_index()
    query_pattern_index = get_shared_query_pattern_index()
    _retriever = _retriever or HybridRetriever(
        schema_index=schema_index,
        entity_index=entity_index,
        value_index=value_index,
        query_pattern_index=query_pattern_index,
    )
    _validator = _validator or PlanValidator(
        schema_index=schema_index,
        entity_index=entity_index,
        value_index=value_index,
    )
    _executor = _executor or ToolExecutor()
    _synthesizer = _synthesizer or ResponseSynthesizer()
    _result_normalizer = _result_normalizer or ResultNormalizer()
    _skeleton_builder = _skeleton_builder or PlanSkeletonBuilder(
        schema_index=schema_index,
        entity_index=entity_index,
        value_index=value_index,
        query_pattern_index=query_pattern_index,
    )
    _multi_task_decomposer = _multi_task_decomposer or MultiTaskDecomposer()
    _subtask_scheduler = _subtask_scheduler or SubTaskScheduler(
        skeleton_builder=_skeleton_builder,
        validator=_validator,
        executor=_executor,
    )
    _gene_extractor = _gene_extractor or GeneExtractor()
    _llm_plan_gen = _llm_plan_gen or LlmPlanGenerator()
    _cross_validator = _cross_validator or CrossValidator()
    _slot_validator = _slot_validator or SlotValidator(
        schema_index=schema_index,
        entity_index=entity_index,
    )
    _empty_recovery = _empty_recovery or EmptyResultRecovery(
        executor=_executor,
        error_recovery=_synthesizer._error_recovery,
    )
    return (
        _retriever,
        _validator,
        _executor,
        _synthesizer,
        _skeleton_builder,
        _multi_task_decomposer,
        _subtask_scheduler,
        _result_normalizer,
        _gene_extractor,
        _llm_plan_gen,
        _cross_validator,
        _slot_validator,
        _empty_recovery,
    )


def _unpack_components(components):
    """Accept both the current 13-item tuple and older 8-item test doubles."""
    if len(components) == 13:
        return components
    if len(components) == 8:
        retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer = components
        return (
            retriever,
            validator,
            executor,
            synthesizer,
            skeleton_builder,
            decomposer,
            scheduler,
            result_normalizer,
            None,
            None,
            None,
            None,
            None,
        )
    raise ValueError(f"Unsupported component bundle size: {len(components)}")
def get_ai_response(messages: list[dict], session_key: str = "default") -> dict:
    total_start = time.perf_counter()
    timings = _new_timings()
    key, _, _ = _api_config()
    if not key:
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": "Please configure the AI API key.", "sources": []}, timings, total_start)
    current_message = messages[-1] if messages else {}
    query = str(current_message.get("content", "")).strip()
    is_clarification_choice = bool(current_message.get("clarification_choice"))
    conversation_history = [m for m in (messages[:-1] if len(messages) > 1 else []) if m.get("role") and m.get("content")]
    if not query:
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": "I did not receive a question.", "sources": []}, timings, total_start)
    retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer, gene_extractor, llm_plan_gen, cross_validator, slot_validator, empty_recovery = _unpack_components(_components())
    try:
        # ── Phase 0: Handle pending clarification ──
        pending = _pending_store.get_open(session_key)
        if pending:
            result = _handle_pending_clarification(
                query, pending, session_key, retriever, validator, executor, synthesizer, skeleton_builder, timings=timings
            )
            if result:
                return _attach_timings(result, timings, total_start)
            _pending_store.clear(session_key)
        elif is_clarification_choice:
            message = "The clarification request has expired. Please ask the original question again."
            response = _response_pipeline_metadata(
                response={
                "intent": "chat_qa",
                "mode": "clarify",
                "content": message,
                "markdown": message,
                "sources": [],
                "clarification_needed": True,
                "clarification_reason": "pending_clarification_expired",
            },
                last_stage="clarify",
                status="clarify",
                plan_summary={
                    "tool": "clarify",
                    "task_type": "clarify",
                    "tables": [],
                    "filters": [],
                },
            )
            return _attach_timings(response, timings, total_start)
        if _is_product_help_query(query):
            route_start = time.perf_counter()
            route_result = retriever.route_intent(query)
            if isinstance(route_result, (list, tuple)):
                help_intent = route_result[0] if route_result else "database_query"
            else:
                help_intent = str(route_result or "database_query")
            _record_timing(timings, "route", route_start)
            retrieval_start = time.perf_counter()
            hints = retriever.extract_hints(query, include_patterns=False)
            context = retriever.retrieve(query, help_intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            if not isinstance(context, dict):
                context = {}
            context["help_reference"] = _load_help_reference()
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a help answer right now. ({str(exc)[:100]})"
            response = {
                "intent": "chat_qa",
                "mode": "answer",
                "content": text,
                "markdown": text,
                "sources": [],
                "metadata": {"answer_mode": "product_help"},
            }
            response = _response_pipeline_metadata(
                response=response,
                last_stage="product_help",
                status="success",
                capability_decision={
                    "capability": "product_help",
                    "reason": "product help language",
                    "requires_sql": False,
                    "tables": list(context.get("table_hints") or []),
                },
                plan_summary={
                    "tool": "answer",
                    "task_type": "explain",
                    "tables": list(context.get("table_hints") or []),
                    "filters": [],
                },
            )
            return _attach_timings(_attach_followup_questions(response, query, context), timings, total_start)
        # ── Phase 1: Multi-task gate ──
        if decomposer.is_multi_task(query):
            sub_questions = decomposer.decompose(query)
            if len(sub_questions) > 1:
                return _execute_multi_task(
                    query=query,
                    sub_questions=sub_questions,
                    session_key=session_key,
                    retriever=retriever,
                    validator=validator,
                    executor=executor,
                    synthesizer=synthesizer,
                    skeleton_builder=skeleton_builder,
                    result_normalizer=result_normalizer,
                    scheduler=scheduler,
                    conversation_history=conversation_history,
                    timings=timings,
                )
        # ── Phase 2: Single-task skeleton-first flow ──
        return _execute_single_task(
            query=query,
            session_key=session_key,
            retriever=retriever,
            validator=validator,
            executor=executor,
            synthesizer=synthesizer,
            skeleton_builder=skeleton_builder,
            conversation_history=conversation_history,
            timings=timings,
        )
    except ValidationError as exc:
        fallback_plan = _fallback_plan(query)
        if fallback_plan:
            try:
                fallback_plan = validator.validate_and_fix_plan(fallback_plan)
                validator.validate(fallback_plan)
                return synthesizer.synthesize(fallback_plan, executor.execute(fallback_plan), query, conversation_history=conversation_history)
            except Exception as exc:
                log.warning("[ai_service] fallback plan failed: %s", exc)
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "error",
            "content": "I could not build a valid database query for this request.",
            "sources": [],
            "error_code": "invalid_query_plan",
            "retry_query": query,
            "validation_error": str(exc),
            "metadata": {
                "answer_mode": "invalid_query_plan",
                "pipeline_trace": {
                    "last_stage": "validation_error",
                    "execution_status": "error",
                    "failure_reason": str(exc),
                },
            },
        }, timings, total_start)
    except Exception as exc:
        log.exception("[ai_service] get_ai_response failed")
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "error",
            "content": "I encountered an error while processing your request.",
            "sources": [],
            "retry_query": query,
            "error_code": "internal_error",
            "detail": str(exc)[:500],
            "metadata": {
                "answer_mode": "internal_error",
                "pipeline_trace": {
                    "last_stage": "internal_error",
                    "execution_status": "error",
                    "failure_reason": str(exc)[:500],
                },
            },
        }, timings, total_start)
def get_ai_response_stream(messages: list[dict], session_key: str = "default"):
    """SSE streaming version of get_ai_response.

    Yields dicts representing SSE events:
      {"type": "status", "status": ..., "detail": ...}
      {"type": "tool",    "tool": ...,    "summary": ...}
      {"type": "content", "content": ...}
      {"type": "result",  "data": ...}      # final complete response
      {"type": "error",   "content": ...}
    """
    total_start = time.perf_counter()
    timings = _new_timings()
    key, _, _ = _api_config()
    if not key:
        yield {"type": "error", "content": "Please configure the AI API key."}
        return

    current_message = messages[-1] if messages else {}
    query = str(current_message.get("content", "")).strip()
    is_clarification_choice = bool(current_message.get("clarification_choice"))
    conversation_history = [
        m for m in (messages[:-1] if len(messages) > 1 else [])
        if m.get("role") and m.get("content")
    ]
    if not query:
        yield {"type": "error", "content": "I did not receive a question."}
        return

    yield {"type": "status", "status": "Analyzing question", "detail": "Checking intent and preparing retrieval."}

    (
        retriever, validator, executor, synthesizer, skeleton_builder,
        decomposer, scheduler, result_normalizer, gene_extractor,
        llm_plan_gen, cross_validator, slot_validator, empty_recovery,
    ) = _unpack_components(_components())

    try:
        # -- Phase 0: Handle pending clarification --
        pending = _pending_store.get_open(session_key)
        if pending:
            result = _handle_pending_clarification(
                query, pending, session_key, retriever, validator,
                executor, synthesizer, skeleton_builder, timings=timings,
            )
            if result:
                yield {"type": "result", "data": _attach_timings(result, timings, total_start)}
                return
            _pending_store.clear(session_key)
        elif is_clarification_choice:
            message = "The clarification request has expired. Please ask the original question again."
            response = _response_pipeline_metadata(
                response={
                    "intent": "chat_qa", "mode": "clarify",
                    "content": message, "markdown": message,
                    "sources": [], "clarification_needed": True,
                    "clarification_reason": "pending_clarification_expired",
                },
                last_stage="clarify", status="clarify",
                plan_summary={"tool": "clarify", "task_type": "clarify", "tables": [], "filters": []},
            )
            yield {"type": "result", "data": _attach_timings(response, timings, total_start)}
            return

        # -- Product help fast path --
        if _is_product_help_query(query):
            yield {"type": "status", "status": "Generating help answer", "detail": "Retrieving documentation."}
            route_start = time.perf_counter()
            route_result = retriever.route_intent(query)
            help_intent = route_result[0] if isinstance(route_result, (list, tuple)) and route_result else str(route_result or "database_query")
            _record_timing(timings, "route", route_start)

            retrieval_start = time.perf_counter()
            hints = retriever.extract_hints(query, include_patterns=False)
            context = retriever.retrieve(query, help_intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            if not isinstance(context, dict):
                context = {}
            context["help_reference"] = _load_help_reference()

            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a help answer right now. ({str(exc)[:100]})"

            response = {"intent": "chat_qa", "mode": "answer", "content": text, "markdown": text, "sources": [], "metadata": {"answer_mode": "product_help"}}
            response = _response_pipeline_metadata(
                response=response, last_stage="product_help", status="success",
                capability_decision={"capability": "product_help", "reason": "product help language", "requires_sql": False, "tables": list(context.get("table_hints") or [])},
                plan_summary={"tool": "answer", "task_type": "explain", "tables": list(context.get("table_hints") or []), "filters": []},
            )
            response = _attach_timings(_attach_followup_questions(response, query, context), timings, total_start)
            yield {"type": "content", "content": text}
            yield {"type": "result", "data": response}
            return

        # -- Phase 1: Multi-task gate --
        if decomposer.is_multi_task(query):
            sub_questions = decomposer.decompose(query)
            if len(sub_questions) > 1:
                yield {"type": "status", "status": "Decomposing question", "detail": f"Splitting into {len(sub_questions)} sub-tasks."}
                result = _execute_multi_task(
                    query=query, sub_questions=sub_questions, session_key=session_key,
                    retriever=retriever, validator=validator, executor=executor,
                    synthesizer=synthesizer, skeleton_builder=skeleton_builder,
                    result_normalizer=result_normalizer, scheduler=scheduler,
                    conversation_history=conversation_history, timings=timings,
                )
                yield {"type": "content", "content": result.get("markdown") or result.get("content", "")}
                yield {"type": "result", "data": _attach_timings(result, timings, total_start)}
                return

        # -- Phase 2: Single-task pipeline --
        yield {"type": "status", "status": "Routing request", "detail": "Determining the best capability for your question."}
        for event in _execute_single_task_stream(
            query=query, session_key=session_key,
            retriever=retriever, validator=validator, executor=executor,
            synthesizer=synthesizer, skeleton_builder=skeleton_builder,
            conversation_history=conversation_history, timings=timings,
        ):
            yield event

    except ValidationError as exc:
        fallback_plan = _fallback_plan(query)
        if fallback_plan:
            try:
                fallback_plan = validator.validate_and_fix_plan(fallback_plan)
                validator.validate(fallback_plan)
                resp = synthesizer.synthesize(fallback_plan, executor.execute(fallback_plan), query, conversation_history=conversation_history)
                yield {"type": "content", "content": resp.get("markdown") or resp.get("content", "")}
                yield {"type": "result", "data": resp}
                return
            except Exception:
                log.warning("[ai_service] fallback plan failed", exc_info=True)
        err = _attach_timings({
            "intent": "chat_qa", "mode": "error",
            "content": "I could not build a valid database query for this request.",
            "sources": [], "error_code": "invalid_query_plan", "retry_query": query,
            "validation_error": str(exc),
            "metadata": {"answer_mode": "invalid_query_plan", "pipeline_trace": {"last_stage": "validation_error", "execution_status": "error", "failure_reason": str(exc)}},
        }, timings, total_start)
        yield {"type": "error", "content": err.get("content", "")}
        yield {"type": "result", "data": err}
    except Exception as exc:
        log.exception("[ai_service] get_ai_response_stream failed")
        err = _attach_timings({
            "intent": "chat_qa", "mode": "error",
            "content": "I encountered an error while processing your request.",
            "sources": [], "error_code": "internal_error", "detail": str(exc)[:500],
            "metadata": {"answer_mode": "internal_error", "pipeline_trace": {"last_stage": "internal_error", "execution_status": "error", "failure_reason": str(exc)[:500]}},
        }, timings, total_start)
        yield {"type": "error", "content": err.get("content", "")}
        yield {"type": "result", "data": err}

def _execute_single_task_stream(
    query, session_key, retriever, validator, executor, synthesizer,
    skeleton_builder, selected_entity=None, forced_capability=None,
    conversation_history=None, timings=None,
):
    """Generator version of _execute_single_task that yields SSE events."""
    route_start = time.perf_counter()
    hints = retriever.extract_hints(query, include_patterns=True)
    capability_decision = _capability_router.decide(query, hints)
    if forced_capability in {"database_query", "concept_answer"}:
        capability_decision.capability = forced_capability
        capability_decision.requires_sql = forced_capability == "database_query"
        capability_decision.reason = f"user clarified {forced_capability}"
        hints.pop("capability_policy", None)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)

    # -- Non-database paths --
    if capability_decision.capability in {"product_help"}:
        yield {"type": "status", "status": "Generating answer", "detail": "Using domain knowledge to answer your question."}
        retrieval_start = time.perf_counter()
        hints["capability_decision"] = capability_decision
        context = retriever.retrieve(query, intent, hints)
        if capability_decision.capability == "product_help":
            context["help_reference"] = _load_help_reference()
        _record_timing(timings, "retrieval", retrieval_start)
        try:
            llm_start = time.perf_counter()
            text = _call_answer_llm(query, context)
            _record_timing(timings, "llm", llm_start)
        except Exception as exc:
            text = f"I could not generate an answer right now. ({str(exc)[:100]})"
        answer_mode = "product_help" if capability_decision.capability == "product_help" else "concept_answer"
        response = {"intent": "chat_qa", "mode": "answer", "content": text, "markdown": text, "sources": [], "metadata": {"answer_mode": answer_mode, "capability": capability_decision.capability, "capability_reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql}}
        response = _response_pipeline_metadata(response=response, last_stage="route", status="success", capability_decision={"capability": capability_decision.capability, "reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql, "tables": list(capability_decision.tables or [])}, plan_summary={"tool": "answer", "task_type": "explain", "tables": list(capability_decision.tables or []), "filters": []})
        response = _attach_timings(_attach_followup_questions(response, query, context), timings)
        yield {"type": "content", "content": text}
        yield {"type": "result", "data": response}
        return

    if capability_decision.capability == "frontend_navigation":
        routes = capability_decision.tables or hints.get("table_hints", [])
        response = _response_pipeline_metadata(
            response={"intent": "ui_route", "mode": "ui_route", "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.", "route_intents": routes, "sources": [], "metadata": {"capability": capability_decision.capability, "capability_reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql}},
            last_stage="route", status="success",
            capability_decision={"capability": capability_decision.capability, "reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql, "tables": list(routes or [])},
            plan_summary={"tool": "open_table", "task_type": "navigate", "tables": list(routes or []), "filters": []},
        )
        yield {"type": "result", "data": _attach_timings(response, timings)}
        return

    if capability_decision.capability == "ambiguous_capability":
        options = _capability_clarification_options()
        _pending_store.set_open(session_key, original_query=query, ambiguous_slot="capability", candidates=[], clarification_type="capability", options=options, resume_strategy="forced_capability", pending_slot="capability", continuation_context={"reason_code": "ambiguous_capability"})
        response = _capability_clarification_response("ambiguous_capability", options)
        response.setdefault("metadata", {}).update({"capability": capability_decision.capability, "capability_reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql})
        response = _response_pipeline_metadata(response=response, last_stage="route", status="clarify", capability_decision={"capability": capability_decision.capability, "reason": capability_decision.reason, "requires_sql": capability_decision.requires_sql, "tables": list(capability_decision.tables or [])}, plan_summary={"tool": "clarify", "task_type": "clarify", "tables": [], "filters": []})
        yield {"type": "result", "data": _attach_timings(response, timings)}
        return

    # -- Database query path --
    yield {"type": "status", "status": "Building query plan", "detail": "Analyzing your question and generating a structured query."}

    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    ctx = PipelineContext.from_hints(query, hints)
    ctx.decision = capability_decision
    ctx.conversation_history = conversation_history or []

    try:
        bound = _slot_binder.bind(query, hints)
        ctx.bound = bound
        ctx.trusted_constraints = _trusted_constraints_from_bound(bound)
    except Exception:
        pass

    _record_timing(timings, "retrieval", retrieval_start)

    skeleton_start = time.perf_counter()
    try:
        skeleton = skeleton_builder.build(query, ctx.to_hints())
    except Exception:
        skeleton = None
    _record_timing(timings, "retrieval", skeleton_start)

    llm_start = time.perf_counter()
    try:
        ctx.llm_plan = llm_plan_gen.generate(query, ctx.to_hints(), skeleton=skeleton)
    except Exception as exc:
        ctx.llm_plan_errors.append(str(exc)[:200])
        ctx.llm_plan = None
    _record_timing(timings, "llm", llm_start)

    if ctx.llm_plan:
        plan_summary = _plan_summary_from_plan(ctx.llm_plan)
        yield {"type": "tool", "tool": ctx.llm_plan.get("tool", "plan"), "summary": f"Plan: {plan_summary.get('task_type', 'query')} on {', '.join(plan_summary.get('tables', []))}"}

    if not ctx.llm_plan or not ctx.llm_plan.get("tool"):
        response = _validation_error_response(query, ctx, timings, "LLM plan generation failed")
        yield {"type": "error", "content": response.get("content", "")}
        yield {"type": "result", "data": response}
        return

    if ctx.llm_plan.get("tool") == "answer":
        yield {"type": "status", "status": "Generating answer", "detail": "Answering from domain knowledge."}
        context = None
        text = str(ctx.llm_plan.get("text") or "").strip()
        if not text:
            retrieval_start = time.perf_counter()
            context = retriever.retrieve(query, intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"
        response = {"intent": "chat_qa", "mode": "answer", "content": text, "markdown": text, "sources": [], "metadata": {"answer_mode": "llm_plan_text"}}
        response = _response_pipeline_metadata(response=response, last_stage="llm_plan", status="success", ctx=ctx, plan_summary=_plan_summary_from_plan(ctx.llm_plan))
        response = _attach_timings(_attach_followup_questions(response, query, context), timings)
        yield {"type": "content", "content": text}
        yield {"type": "result", "data": response}
        return

    if ctx.llm_plan.get("tool") == "open_table":
        routes = ctx.llm_plan.get("routes") or ctx.llm_plan.get("tables") or []
        response = _response_pipeline_metadata(response={"intent": "ui_route", "mode": "ui_route", "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.", "route_intents": routes, "sources": []}, last_stage="llm_plan", status="success", ctx=ctx, plan_summary=_plan_summary_from_plan(ctx.llm_plan))
        yield {"type": "result", "data": _attach_timings(response, timings)}
        return

    if ctx.llm_plan.get("tool") == "clarify":
        message = ctx.llm_plan.get("message") or "Could you clarify your question?"
        response = _response_pipeline_metadata(response={"intent": "chat_qa", "mode": "clarify", "content": message, "markdown": message, "sources": [], "clarification_needed": True}, last_stage="llm_plan", status="clarify", ctx=ctx, plan_summary=_plan_summary_from_plan(ctx.llm_plan))
        yield {"type": "result", "data": _attach_timings(response, timings)}
        return

    # Stage 7a: Cross-validate
    yield {"type": "status", "status": "Validating plan", "detail": "Cross-validating gene/pest constraints."}
    retrieval_start = time.perf_counter()
    _cross_validator.validate(ctx)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 7b: Slot-level validation
    retrieval_start = time.perf_counter()
    _slot_validator.validate_and_fix(ctx)
    _record_timing(timings, "retrieval", retrieval_start)

    if not ctx.validated_plan:
        err = _validation_error_response(query, ctx, timings, "SlotValidator produced no valid plan.")
        yield {"type": "error", "content": err.get("content", "")}
        yield {"type": "result", "data": err}
        return

    # Stage 8: Execute SQL
    yield {"type": "status", "status": "Executing database query", "detail": "Running the validated query against the database."}
    db_start = time.perf_counter()
    try:
        ctx.sql_compile_status = {"status": "started", "tool": ctx.validated_plan.get("tool")}
        tool_result = executor.execute(ctx.validated_plan)
        ctx.sql_compile_status = {"status": "executed", "tool": ctx.validated_plan.get("tool"), "sql_query": getattr(tool_result, "extra", {}).get("generated_sql")}
    except Exception as exc:
        ctx.sql_compile_status = {"status": "failed", "tool": ctx.validated_plan.get("tool"), "error": str(exc)[:300]}
        err = _validation_error_response(query, ctx, timings, str(exc)[:300])
        yield {"type": "error", "content": err.get("content", "")}
        yield {"type": "result", "data": err}
        return
    ctx.execution_result = tool_result
    _record_timing(timings, "db", db_start)

    row_count = getattr(tool_result, "row_count", 0) or 0
    yield {"type": "tool", "tool": "sql_query", "summary": f"{row_count} rows returned"}

    # Empty result recovery
    if _empty_recovery.recover(ctx):
        if ctx.response:
            yield {"type": "status", "status": "No results found", "detail": "Attempting recovery with relaxed filters."}
            ctx.response = _response_pipeline_metadata(response=ctx.response, last_stage="empty_result_recovery", status="success", ctx=ctx, plan_summary=_plan_summary_from_plan(ctx.validated_plan))
            yield {"type": "content", "content": ctx.response.get("markdown") or ctx.response.get("content", "")}
            yield {"type": "result", "data": _attach_timings(ctx.response, timings)}
            return

    # Stage 9: Synthesize response
    yield {"type": "status", "status": "Drafting final answer", "detail": "Synthesizing the query results into a readable answer."}
    synth_start = time.perf_counter()
    response = synthesizer.synthesize(ctx.validated_plan, tool_result, query, conversation_history=ctx.conversation_history)
    _record_timing(timings, "synthesis", synth_start)

    response = _response_pipeline_metadata(response=response, last_stage="synthesis", status="success", ctx=ctx, plan_summary=_plan_summary_from_plan(ctx.validated_plan))
    response = _attach_timings(_attach_followup_questions(response, query), timings)
    yield {"type": "content", "content": response.get("markdown") or response.get("content", "")}
    yield {"type": "result", "data": response}



def _handle_pending_clarification(
    query, pending, session_key, retriever, validator, executor, synthesizer, skeleton_builder, timings=None
) -> dict | None:
    """Handle pending clarification state. Returns response dict or None to continue."""
    choice = _match_clarification_choice(query, pending)
    if choice:
        choice_value = str(choice.get("value") or choice.get("label") or "").strip()
        _pending_store.resolve_with_choice(session_key, choice_value)
        if getattr(pending, "clarification_type", "slot") == "capability":
            return _execute_single_task(
                pending.original_query,
                session_key,
                retriever,
                validator,
                executor,
                synthesizer,
                skeleton_builder,
                forced_capability=choice_value,
                timings=timings,
            )
        return _execute_single_task(
            pending.original_query,
            session_key,
            retriever,
            validator,
            executor,
            synthesizer,
            skeleton_builder,
            selected_entity=choice,
            timings=timings,
        )
    if _is_continue_query(query):
        return {
            "intent": "chat_qa",
            "mode": "clarify",
            "content": _pending_message({"candidates": pending.candidates}),
            "sources": [],
            "clarification_needed": True,
            "clarification_candidates": pending.candidates,
            "suggestion_groups": _build_suggestion_groups(pending.candidates),
            "metadata": {
                "answer_mode": "clarify",
                "pipeline_trace": {
                    "last_stage": "clarify",
                    "execution_status": "clarify",
                    "failure_reason": "pending clarification requested",
                },
                "plan_summary": {
                    "tool": "clarify",
                    "task_type": "clarify",
                    "tables": [],
                    "filters": [],
                },
            },
        }
    return None
def _execute_single_task(
    query,
    session_key,
    retriever,
    validator,
    executor,
    synthesizer,
    skeleton_builder,
    selected_entity=None,
    forced_capability=None,
    conversation_history=None,
    timings=None,
) -> dict:
    """Single-task pipeline — LLM-first plan generation."""
    route_start = time.perf_counter()
    hints = retriever.extract_hints(query, include_patterns=True)
    capability_decision = _capability_router.decide(query, hints)
    if forced_capability in {"database_query", "concept_answer"}:
        capability_decision.capability = forced_capability
        capability_decision.requires_sql = forced_capability == "database_query"
        capability_decision.reason = f"user clarified {forced_capability}"
        hints.pop("capability_policy", None)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)

    # -- Non-database paths (unchanged) --------------------------------
    if capability_decision.capability in {"product_help"}:
        retrieval_start = time.perf_counter()
        hints["capability_decision"] = capability_decision
        context = retriever.retrieve(query, intent, hints)
        if capability_decision.capability == "product_help":
            context["help_reference"] = _load_help_reference()
        _record_timing(timings, "retrieval", retrieval_start)
        try:
            llm_start = time.perf_counter()
            text = _call_answer_llm(query, context)
            _record_timing(timings, "llm", llm_start)
        except Exception as exc:
            text = f"I could not generate an answer right now. ({str(exc)[:100]})"
        answer_mode = "product_help" if capability_decision.capability == "product_help" else "concept_answer"
        response = {
            "intent": "chat_qa", "mode": "answer",
            "content": text, "markdown": text, "sources": [],
            "metadata": {
                "answer_mode": answer_mode,
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        }
        response = _response_pipeline_metadata(
            response=response,
            last_stage="route",
            status="success",
            capability_decision={
                "capability": capability_decision.capability,
                "reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
                "tables": list(capability_decision.tables or []),
            },
            plan_summary={
                "tool": "answer",
                "task_type": "explain",
                "tables": list(capability_decision.tables or []),
                "filters": [],
            },
        )
        return _attach_timings(_attach_followup_questions(response, query, context), timings)

    if capability_decision.capability == "frontend_navigation":
        routes = capability_decision.tables or hints.get("table_hints", [])
        response = _response_pipeline_metadata(
            response={
            "intent": "ui_route", "mode": "ui_route",
            "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            "route_intents": routes, "sources": [],
            "metadata": {
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        },
            last_stage="route",
            status="success",
            capability_decision={
                "capability": capability_decision.capability,
                "reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
                "tables": list(routes or []),
            },
            plan_summary={
                "tool": "open_table",
                "task_type": "navigate",
                "tables": list(routes or []),
                "filters": [],
            },
        )
        return _attach_timings(response, timings)

    if capability_decision.capability == "ambiguous_capability":
        options = _capability_clarification_options()
        _pending_store.set_open(
            session_key, original_query=query, ambiguous_slot="capability",
            candidates=[], clarification_type="capability", options=options,
            resume_strategy="forced_capability", pending_slot="capability",
            continuation_context={"reason_code": "ambiguous_capability"},
        )
        response = _capability_clarification_response("ambiguous_capability", options)
        response.setdefault("metadata", {}).update({
            "capability": capability_decision.capability,
            "capability_reason": capability_decision.reason,
            "requires_sql": capability_decision.requires_sql,
        })
        response = _response_pipeline_metadata(
            response=response,
            last_stage="route",
            status="clarify",
            capability_decision={
                "capability": capability_decision.capability,
                "reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
                "tables": list(capability_decision.tables or []),
            },
            plan_summary={
                "tool": "clarify",
                "task_type": "clarify",
                "tables": list(capability_decision.tables or []),
                "filters": [],
            },
        )
        return _attach_timings(response, timings)

    # -- Database query path: LLM-First Pipeline -----------------------

    # Handle selected entity from clarification
    if selected_entity:
        selected = dict(selected_entity)
        selected["score"] = 1.0
        selected["matched_alias"] = selected.get("value") or selected.get("label")
        selected.setdefault("source", "user_clarification")
        hints.setdefault("entity_hints", {})["species_candidates"] = [selected]
        hints["entity_hints"]["resolved_entities"] = [selected]
        hints.pop("semantic_frame", None)
        hints.pop("capability_policy", None)
        hints.pop("bound_slots", None)

    # Build PipelineContext
    ctx = PipelineContext(query=query)
    ctx.retrieval.table_hints = list(hints.get("table_hints") or [])
    ctx.retrieval.schema_matches = list(hints.get("schema_matches") or [])
    ctx.retrieval.entity_hints = dict(hints.get("entity_hints") or {})
    ctx.retrieval.gene_candidates = list(hints.get("gene_candidates") or [])
    ctx.retrieval.pattern_candidates = list(hints.get("pattern_candidates") or [])
    ctx.retrieval.value_mappings = list(hints.get("value_mappings") or [])
    ctx.retrieval.index_candidates = list(hints.get("index_candidates") or [])
    ctx.retrieval.query_surface = dict(hints.get("query_surface") or {})
    ctx.decision = capability_decision
    ctx.route_prior = _capability_summary(capability_decision)
    ctx.conversation_history = conversation_history or []
    ctx.timings = timings or _new_timings()

    # Stage 2b: CapabilityRouter.route (for internal routing)
    retrieval_start = time.perf_counter()
    capability = _capability_router.route(query, hints)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 3: Slot binding
    retrieval_start = time.perf_counter()
    bound_slots = hints.get("bound_slots") or _slot_binder.bind(query, hints, capability_decision)
    hints["bound_slots"] = bound_slots
    ctx.bound = bound_slots
    ctx.trusted_constraints = _trusted_constraints_from_bound(bound_slots)
    hints["trusted_constraints"] = ctx.trusted_constraints
    if bound_slots.trusted_species:
        hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
        hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
    else:
        hints.setdefault("entity_hints", {})["species_candidates"] = []
        hints["entity_hints"]["resolved_entities"] = []
    ctx.retrieval.entity_hints = dict(hints.get("entity_hints") or {})
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 4: Semantic IR
    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    hints["capability_result"] = capability_decision
    ctx.semantic_ir = _analytic_intent_resolver.resolve(query, hints)
    hints["semantic_ir"] = ctx.semantic_ir
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 5: Gene extraction
    retrieval_start = time.perf_counter()
    _gene_extractor.extract(ctx)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 6: LLM plan generation
    _llm_plan_gen.generate(ctx)
    if not ctx.llm_plan:
        ctx.llm_plan = _fallback_sql_plan_from_skeleton(query, hints, skeleton_builder, ctx)
        if not ctx.llm_plan:
            response = _response_pipeline_metadata(
                response={
                "intent": "chat_qa", "mode": "error",
                "content": "I could not build a database query plan for this request.",
                "markdown": "I could not build a database query plan for this request.",
                "sources": [],
                "retry_query": query,
                "error_code": "planner_error",
                "metadata": {
                    "answer_mode": "planner_error",
                    "reason": "; ".join(ctx.llm_plan_errors or ["unknown"]),
                },
            },
                last_stage="planner_error",
                status="error",
                reason="; ".join(ctx.llm_plan_errors or ["unknown"]),
                ctx=ctx,
                plan_summary=_plan_summary_from_plan(ctx.llm_plan),
            )
            return _attach_timings(response, timings)
    else:
        try:
            skeleton_hints = ctx.to_hints()
            skeleton_hints["semantic_ir"] = None
            skeleton = skeleton_builder.build(query, skeleton_hints)
            merged_plan = skeleton.merge_llm_plan(ctx.llm_plan) if hasattr(skeleton, "merge_llm_plan") else None
            if isinstance(merged_plan, dict):
                ctx.llm_plan = merged_plan
        except Exception:
            log.warning("[ai_service] deterministic plan lock merge failed", exc_info=True)

    ctx.validation_errors = _plan_transaction_errors(ctx)
    repairable_errors = [
        error for error in ctx.validation_errors
        if error.get("type") in {"plan_conflict", "missing_trusted_constraint"}
    ]
    if repairable_errors:
        if os.environ.get("ENABLE_LLM_PLAN_REPAIR", "").lower() in {"1", "true", "yes"}:
            ctx.repair_attempted = True
            repaired_plan = _llm_plan_gen.repair(ctx, repairable_errors)
            if isinstance(repaired_plan, dict) and repaired_plan:
                ctx.llm_plan = repaired_plan
                ctx.repair_status = "repaired"
                ctx.validation_errors = _plan_transaction_errors(ctx)
            else:
                ctx.repair_status = "repair_failed"
        else:
            ctx.repair_status = "disabled"

    blocking_conflicts = [
        error for error in ctx.validation_errors
        if error.get("type") == "plan_conflict"
        and error.get("expected") == "sql_query"
        and error.get("actual") != "sql_query"
    ]
    has_trusted_constraints = bool((ctx.trusted_constraints or {}).get("filters"))
    if blocking_conflicts and (_has_blocking_sql_action(query) or has_trusted_constraints):
        return _validation_error_response(
            query,
            ctx,
            timings,
            "route prior requires sql_query but LLM plan returned a non-SQL tool",
        )

    # Handle non-SQL plans from LLM
    if ctx.llm_plan.get("tool") == "answer":
        context = None
        text = str(ctx.llm_plan.get("text") or "").strip()
        if not text:
            retrieval_start = time.perf_counter()
            context = retriever.retrieve(query, intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"
        response = {
            "intent": "chat_qa", "mode": "answer",
            "content": text, "markdown": text, "sources": [],
            "metadata": {
                "answer_mode": "concept_answer"
                if (ctx.route_prior or {}).get("capability") == "concept_answer"
                else "llm_plan_text"
            },
        }
        response = _response_pipeline_metadata(
            response=response,
            last_stage="llm_plan",
            status="success",
            ctx=ctx,
            plan_summary=_plan_summary_from_plan(ctx.llm_plan),
        )
        return _attach_timings(_attach_followup_questions(response, query, context), timings)

    if ctx.llm_plan.get("tool") == "open_table":
        routes = ctx.llm_plan.get("routes") or ctx.llm_plan.get("tables") or []
        response = _response_pipeline_metadata(
            response={
            "intent": "ui_route", "mode": "ui_route",
            "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            "route_intents": routes, "sources": [],
        },
            last_stage="llm_plan",
            status="success",
            ctx=ctx,
            plan_summary=_plan_summary_from_plan(ctx.llm_plan),
        )
        return _attach_timings(response, timings)

    if ctx.llm_plan.get("tool") == "clarify":
        message = ctx.llm_plan.get("message") or "Could you clarify your question?"
        response = _response_pipeline_metadata(
            response={
            "intent": "chat_qa", "mode": "clarify",
            "content": message, "markdown": message, "sources": [],
            "clarification_needed": True,
        },
            last_stage="llm_plan",
            status="clarify",
            ctx=ctx,
            plan_summary=_plan_summary_from_plan(ctx.llm_plan),
        )
        return _attach_timings(response, timings)

    # Stage 7a: Cross-validate (gene/pest reconciliation)
    retrieval_start = time.perf_counter()
    _cross_validator.validate(ctx)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 7b: Slot-level validation and fixing
    retrieval_start = time.perf_counter()
    _slot_validator.validate_and_fix(ctx)
    _record_timing(timings, "retrieval", retrieval_start)

    if not ctx.validated_plan:
        raise ValidationError("SlotValidator produced no valid plan.")

    # Stage 8: Execute SQL
    db_start = time.perf_counter()
    try:
        ctx.sql_compile_status = {"status": "started", "tool": ctx.validated_plan.get("tool")}
        tool_result = executor.execute(ctx.validated_plan)
        ctx.sql_compile_status = {
            "status": "executed",
            "tool": ctx.validated_plan.get("tool"),
            "sql_query": getattr(tool_result, "extra", {}).get("generated_sql"),
        }
    except Exception as exc:
        ctx.sql_compile_status = {
            "status": "failed",
            "tool": ctx.validated_plan.get("tool"),
            "error": str(exc)[:300],
        }
        return _validation_error_response(query, ctx, timings, str(exc)[:300])
    ctx.execution_result = tool_result
    _record_timing(timings, "db", db_start)

    # Empty result recovery
    if _empty_recovery.recover(ctx):
        if ctx.response:
            ctx.response = _response_pipeline_metadata(
                response=ctx.response,
                last_stage="empty_result_recovery",
                status="success",
                ctx=ctx,
                plan_summary=_plan_summary_from_plan(ctx.validated_plan),
            )
        return _attach_timings(ctx.response, timings)

    # Stage 9: Synthesize response
    synth_start = time.perf_counter()
    response = synthesizer.synthesize(ctx.validated_plan, tool_result, query, conversation_history=ctx.conversation_history)
    _record_timing(timings, "synthesis", synth_start)

    # Attach plan metadata
    response = _response_pipeline_metadata(
        response=response,
        last_stage="synthesis",
        status="success",
        ctx=ctx,
        plan_summary=_plan_summary_from_plan(ctx.validated_plan),
    )

    return _attach_timings(_attach_followup_questions(response, query), timings)

def _execute_multi_task(
    query,
    sub_questions,
    session_key,
    retriever,
    validator,
    executor,
    synthesizer,
    skeleton_builder,
    result_normalizer,
    scheduler,
    conversation_history=None,
    timings=None,
) -> dict:
    """Multi-task pipeline: decompose, schedule, execute, unify."""
    ctx = MultiTaskContext(
        original_query=query,
        sub_questions=sub_questions,
        session_key=session_key,
        conversation_history=conversation_history,
    )
    route_start = time.perf_counter()
    hints = retriever.extract_hints(query, include_patterns=True)
    capability_decision = _capability_router.decide(query, hints)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)
    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    resolved_scope = skeleton_builder.resolve_scope(query, hints)
    _record_timing(timings, "retrieval", retrieval_start)
    ctx.shared_scope = {
        "table_hints": resolved_scope.tables or hints.get("table_hints", []),
        "entity_hints": hints.get("entity_hints", {}),
        "value_mappings": hints.get("value_mappings", []),
        "schema_matches": hints.get("schema_matches", []),
        "scope_reason": resolved_scope.reason,
        "scope_provenance": resolved_scope.provenance,
    }
    def build_skeleton_fn(q: str, h: dict) -> "PlanSkeleton":
        merged_hints = {**ctx.shared_scope, **h}
        merged_hints["semantic_ir"] = _analytic_intent_resolver.resolve(q, merged_hints)
        return skeleton_builder.build(q, merged_hints)
    def execute_plan_fn(plan: dict):
        db_start = time.perf_counter()
        result = executor.execute(plan)
        _record_timing(timings, "db", db_start)
        return result
    ctx = scheduler.execute_serial(ctx, build_skeleton_fn, execute_plan_fn)
    synth_start = time.perf_counter()
    response = _unify_multi_task_results(ctx, synthesizer, result_normalizer)
    _record_timing(timings, "synthesis", synth_start)
    plan_summary = {}
    for result in ctx.results:
        if result.plan:
            plan_summary = _plan_summary_from_plan(result.plan)
            break
    response = _response_pipeline_metadata(
        response=response,
        last_stage="multi_task",
        status="success",
        plan_summary=plan_summary,
    )
    return _attach_timings(response, timings)
def _unify_multi_task_results(ctx: MultiTaskContext, synthesizer, result_normalizer) -> dict:
    """Merge multi-task results into a single unified response."""
    payloads = []
    for result in ctx.results:
        payloads.append(
            {
                "question": result.subquestion.text,
                "plan": result.plan or {},
                "tool_result": result.execution_result,
                "status": result.status,
                "error": result.error,
            }
        )
    if not payloads:
        response = {
            "intent": "chat_qa",
            "mode": "chat_qa",
            "content": "I could not process any of your questions.",
            "sources": [],
        }
        return _attach_followup_questions(
            response,
            ctx.original_query,
            {"multi_task": True, "subtask_count": len(ctx.sub_questions), "sub_questions": [item.text for item in ctx.sub_questions]},
        )
    normalized = result_normalizer.normalize_multi(payloads)
    response = synthesizer.synthesize_multi(normalized, conversation_history=ctx.conversation_history)
    response.setdefault("metadata", {})
    response["metadata"].update(
        {
            "multi_task": True,
            "subtask_count": normalized.get("subtask_count", len(ctx.sub_questions)),
            "success_count": normalized.get("success_count", 0),
            "failed_count": normalized.get("failed_count", 0),
            "row_count": normalized.get("row_count", 0),
        }
    )
    return response

