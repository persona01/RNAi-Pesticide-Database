"""Hybrid RAG orchestrator for the RNAi database assistant.

Multi-task pipeline:
  user message → multi-task gate → decompose → build skeletons →
  schedule → execute → collect results → unified synthesize → frontend
"""

from __future__ import annotations

import json
import os
import re
import traceback
import time
from functools import lru_cache
from pathlib import Path

import requests

from runtime_env import load_backend_env
from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

from .capability_router import CapabilityRouter
from .hybrid_retriever import HybridRetriever, IntentRoute
from .ai_indexes._common import normalize_text
from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_query_pattern_index,
    get_shared_schema_index,
    get_shared_value_index,
)
from .clarification_gate import ClarificationDecision, ClarificationGate
from .rarity_gate import RarityGate
from .plan_validator import PlanValidator, ValidationError
from .pending_clarification_store import PendingClarificationStore
from .response_synthesizer import ResponseSynthesizer
from .result_normalizer import ResultNormalizer
from .tool_executor import ToolExecutor
from .multi_task_decomposer import MultiTaskDecomposer
from .subtask_scheduler import MultiTaskContext, SubTaskScheduler
from .plan_skeleton_builder import PlanSkeletonBuilder
from .trusted_slot_binder import TrustedSlotBinder
from .analytic_intent import AnalyticIntentResolver

load_backend_env()

_retriever = None
_validator = None
_executor = None
_synthesizer = None
_pending_store = PendingClarificationStore()
_clarification_gate = ClarificationGate()
_rarity_gate = RarityGate()
_skeleton_builder = None
_multi_task_decomposer = None
_subtask_scheduler = None
_result_normalizer = None
_capability_router = CapabilityRouter()
_slot_binder = TrustedSlotBinder()
_analytic_intent_resolver = AnalyticIntentResolver()

_HELP_DOC_PATH = Path(__file__).resolve().parents[2] / "public" / "RAGdictionary" / "text-to-structure.md"
_LLM_REQUEST_TIMEOUT_SECONDS = 12


def _compact_text(text: str | None) -> str:
    return normalize_text(text).replace(" ", "")


def _new_timings() -> dict[str, float]:
    return {"route": 0.0, "retrieval": 0.0, "db": 0.0, "llm": 0.0, "synthesis": 0.0}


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




def _attach_db_breakdown(response: dict, tool_result) -> dict:
    """Attach db_breakdown_ms from tool result to response metadata."""
    db_timings = getattr(tool_result, "extra", None)
    if isinstance(db_timings, dict):
        db_timings = db_timings.get("db_timings")
    if isinstance(db_timings, dict):
        response.setdefault("metadata", {})["db_breakdown_ms"] = db_timings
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




@lru_cache(maxsize=1)
def _load_help_reference() -> str:
    if not _HELP_DOC_PATH.exists():
        return ""
    try:
        return _HELP_DOC_PATH.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _is_product_help_query(query: str) -> bool:
    query_norm = _compact_text(query)
    if not query_norm:
        return False
    return any(_compact_text(term) in query_norm for term in _PRODUCT_HELP_TERMS)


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
    candidates = pending.get("candidates", []) if isinstance(pending, dict) else pending.candidates
    for candidate in candidates:
        terms = [candidate.get("label"), candidate.get("value"), *candidate.get("aliases", [])]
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


def _should_clarify_entity(entity_hints: dict) -> bool:
    return bool(_clarification_gate._ambiguous_species_candidates(entity_hints))


def _clarification_response(decision: ClarificationDecision) -> dict:
    question = decision.question or "请补充必要信息后继续。"
    return {
        "intent": "chat_qa",
        "mode": "clarify",
        "content": question,
        "markdown": question,
        "sources": [],
        "clarification_needed": True,
        "clarification_reason": decision.reason_code,
        "clarification_slot": decision.slot,
        "clarification_candidates": decision.candidates,
    }


def _api_config():
    return (
        DEEPSEEK_API_KEY or os.environ.get("OPENAI_API_KEY"),
        DEEPSEEK_API_BASE,
        DEEPSEEK_MODEL,
    )


def _call_llm(messages):
    key, base, model = _api_config()
    if not key:
        raise ValueError("API Key not configured.")
    response = requests.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "messages": messages, "temperature": 0.1, "response_format": {"type": "json_object"}},
        timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
    )


def _operation_value(operation) -> str:
    return getattr(operation, "value", operation)


def _intent_for_capability(capability_name: str, current_intent):
    if capability_name == "database_query":
        return IntentRoute.QUERY
    if capability_name == "product_help":
        return IntentRoute.HELP
    if capability_name == "concept_answer":
        return IntentRoute.ANSWER
    if capability_name == "frontend_navigation":
        return IntentRoute.NAVIGATE
    if capability_name in {"record_lookup", "aggregate_query", "evidence_lookup"}:
        return IntentRoute.QUERY
    return current_intent


def _intent_for_decision(decision) -> IntentRoute:
    mapping = {
        "product_help": IntentRoute.HELP,
        "concept_answer": IntentRoute.ANSWER,
        "frontend_navigation": IntentRoute.NAVIGATE,
        "database_query": IntentRoute.QUERY,
        "ambiguous_capability": IntentRoute.ANSWER,
    }
    return mapping.get(getattr(decision, "capability", ""), IntentRoute.ANSWER)


def _attach_plan_metadata(response: dict, skeleton, plan: dict | None = None) -> dict:
    metadata = dict(getattr(skeleton, "metadata", {}) or {})
    if plan:
        metadata["plan_summary"] = {
            "tool": plan.get("tool"),
            "task_type": plan.get("task_type"),
            "tables": list(plan.get("tables") or []),
            "filters": list(plan.get("filters") or []),
        }
    if metadata:
        response.setdefault("metadata", {})
        response["metadata"].update(metadata)
    return response
    response.raise_for_status()
    return response.json()


def _call_answer_llm(query: str, context: dict) -> str:
    key, base, model = _api_config()
    if not key:
        raise ValueError("API Key not configured.")
    response = requests.post(
        f"{base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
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


def _planner_prompt(query: str, context: dict):
    return f"""You are the structured planner for an RNAi pesticide database.
Return one JSON object only. Do not return SQL.
Supported task_type/tool values:
- database_query / sql_query for factual database queries
- navigate / open_table for opening a frontend data table
- answer / answer for conceptual explanations

Do not request clarification. User-visible clarification is handled before planning
when a required slot has multiple valid bindings.

For sql_query use: tables, filters, select, aggregations, group_by, order_by, limit.
Valid tables: sigs, higs, migs, vigs, others.
Treat Knockdown Efficiency as categorical values High, Medium, Low, or N/A.
Context: {json.dumps(context, ensure_ascii=False)}
Question: {query}"""


def _parse_plan(raw: str):
    raw = (raw or "").strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.IGNORECASE)
    if match:
        raw = match.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    return json.loads(raw[start:end + 1]) if start >= 0 and end > start else None


def _components():
    global _retriever, _validator, _executor, _synthesizer, _skeleton_builder, _multi_task_decomposer, _subtask_scheduler, _result_normalizer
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
    return (
        _retriever,
        _validator,
        _executor,
        _synthesizer,
        _skeleton_builder,
        _multi_task_decomposer,
        _subtask_scheduler,
        _result_normalizer,
    )


def get_ai_response(messages: list[dict], session_key: str = "default") -> dict:
    total_start = time.perf_counter()
    timings = _new_timings()
    key, _, _ = _api_config()
    if not key:
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": "Please configure the AI API key.", "sources": []}, timings, total_start)
    query = str((messages[-1] if messages else {}).get("content", "")).strip()
    if not query:
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": "I did not receive a question.", "sources": []}, timings, total_start)

    retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer = _components()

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
        if _is_product_help_query(query):
            route_start = time.perf_counter()
            help_intent = retriever.route_intent(query)[0]
            _record_timing(timings, "route", route_start)
            retrieval_start = time.perf_counter()
            hints = retriever.extract_hints(query, include_patterns=False)
            context = retriever.retrieve(query, help_intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            context["help_reference"] = _load_help_reference()
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a help answer right now. ({str(exc)[:100]})"
            return _attach_timings({
                "intent": "chat_qa",
                "mode": "answer",
                "content": text,
                "markdown": text,
                "sources": [],
                "metadata": {"answer_mode": "product_help"},
            }, timings, total_start)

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
            timings=timings,
        )

    except ValidationError as exc:
        fallback_plan = _fallback_plan(query)
        if fallback_plan:
            try:
                fallback_plan = validator.validate_and_fix_plan(fallback_plan)
                validator.validate(fallback_plan)
                return synthesizer.synthesize(fallback_plan, executor.execute(fallback_plan), query)
            except Exception:
                pass
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "error",
            "content": "I could not build a valid database query for this request.",
            "sources": [],
            "error_code": "invalid_query_plan",
            "validation_error": str(exc),
        }, timings, total_start)
    except Exception as exc:
        traceback.print_exc()
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": f"I encountered an error while processing your request. ({str(exc)[:100]})", "sources": [], "error": str(exc)}, timings, total_start)


def _handle_pending_clarification(
    query, pending, session_key, retriever, validator, executor, synthesizer, skeleton_builder, timings=None
) -> dict | None:
    """Handle pending clarification state. Returns response dict or None to continue."""
    choice = _match_clarification_choice(query, pending)
    if choice:
        _pending_store.resolve(session_key)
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
        }
    return None


def _execute_single_task(
    query, session_key, retriever, validator, executor, synthesizer, skeleton_builder, selected_entity=None, timings=None
) -> dict:
    """Single-task pipeline with skeleton-first planning."""

    route_start = time.perf_counter()
    capability_decision = _capability_router.decide(query)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)

    if capability_decision.capability in {"product_help", "concept_answer"}:
        retrieval_start = time.perf_counter()
        hints = retriever.extract_hints(query, include_patterns=False)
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
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "answer",
            "content": text,
            "markdown": text,
            "sources": [],
            "metadata": {
                "answer_mode": answer_mode,
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        }, timings)

    if capability_decision.capability == "frontend_navigation":
        routes = capability_decision.tables or retriever.extract_hints(query, include_patterns=False).get("table_hints", [])
        return _attach_timings({
            "intent": "ui_route",
            "mode": "ui_route",
            "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            "route_intents": routes,
            "sources": [],
            "metadata": {
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        }, timings)

    if capability_decision.capability == "ambiguous_capability":
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "clarify",
            "content": "Please clarify whether you want a conceptual explanation or a database query.",
            "markdown": "Please clarify whether you want a conceptual explanation or a database query.",
            "sources": [],
            "clarification_needed": True,
            "clarification_reason": "ambiguous_capability",
            "metadata": {
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        }, timings)

    retrieval_start = time.perf_counter()
    hints = retriever.extract_hints(query)
    if selected_entity:
        selected = dict(selected_entity)
        selected["score"] = 1.0
        selected["matched_alias"] = selected.get("value") or selected.get("label")
        selected.setdefault("source", "user_clarification")
        hints.setdefault("entity_hints", {})["species_candidates"] = [selected]
        hints["entity_hints"]["resolved_entities"] = [selected]
    capability = _capability_router.route(query, hints)
    bound_slots = _slot_binder.bind(query, hints, capability)
    hints["capability_decision"] = capability_decision
    hints["capability_result"] = capability
    hints["bound_slots"] = bound_slots
    if bound_slots.trusted_species:
        hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
        hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
    else:
        hints.setdefault("entity_hints", {})["species_candidates"] = []
        hints["entity_hints"]["resolved_entities"] = []
    hints["semantic_ir"] = _analytic_intent_resolver.resolve(query, hints)
    intent = _intent_for_capability(capability.capability, intent)
    context = retriever.retrieve(query, intent, hints)
    _record_timing(timings, "retrieval", retrieval_start)

    rarity_decision = _rarity_gate.evaluate(query, hints)
    if rarity_decision.required:
        try:
            llm_start = time.perf_counter()
            text = _call_answer_llm(
                query,
                {
                    **context,
                    "rarity_reason": rarity_decision.reason_code,
                    "rarity_message": rarity_decision.message,
                },
            )
            _record_timing(timings, "llm", llm_start)
        except Exception as exc:
            text = "I could not confidently resolve this rare entity right now. ({})".format(str(exc)[:100])
        return _attach_timings({
            "intent": "chat_qa",
            "mode": "answer",
            "content": text,
            "markdown": text,
            "sources": [],
            "metadata": {
                "answer_mode": "rare_ambiguous",
                "ambiguity_reason": rarity_decision.reason_code,
            },
        }, timings)

    retrieval_start = time.perf_counter()
    skeleton = skeleton_builder.build(query, hints)
    _record_timing(timings, "retrieval", retrieval_start)

    retrieval_start = time.perf_counter()
    decision = _clarification_gate.evaluate(query, skeleton, hints)
    _record_timing(timings, "retrieval", retrieval_start)
    if decision.required:
        if decision.candidates:
            _pending_store.set_open(
                session_key,
                original_query=query,
                ambiguous_slot=decision.slot or "Target Pest",
                candidates=decision.candidates,
                pending_slot=decision.slot,
                continuation_context={"reason_code": decision.reason_code},
            )
        return _attach_timings(_clarification_response(decision), timings)

    operation = _operation_value(skeleton.operation)
    if operation in ("navigate", "explain"):
        if operation == "navigate":
            routes = skeleton.tables or retriever.extract_hints(query).get("table_hints", [])
            response = {
                "intent": "ui_route",
                "mode": "ui_route",
                "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
                "route_intents": routes,
                "sources": [],
            }
            return _attach_timings(_attach_plan_metadata(response, skeleton), timings)
        if operation == "explain":
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"
            response = {
                "intent": "chat_qa",
                "mode": "answer",
                "content": text,
                "markdown": text,
                "sources": [],
            }
            return _attach_timings(_attach_plan_metadata(response, skeleton), timings)

    if operation in ("list", "lookup") and skeleton.tables:
        plan = skeleton.to_plan_dict()
        retrieval_start = time.perf_counter()
        plan = validator.validate_and_fix_plan(plan)
        validator.validate(plan)
        _record_timing(timings, "retrieval", retrieval_start)
        db_start = time.perf_counter()
        tool_result = executor.execute(plan)
        _record_timing(timings, "db", db_start)
        synth_start = time.perf_counter()
        response = synthesizer.synthesize(plan, tool_result, query)
        _record_timing(timings, "synthesis", synth_start)
        _attach_db_breakdown(response, tool_result)
        return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)

    if skeleton.tables and skeleton.aggregations:
        plan = skeleton.to_plan_dict()
        retrieval_start = time.perf_counter()
        plan = validator.validate_and_fix_plan(plan)
        validator.validate(plan)
        _record_timing(timings, "retrieval", retrieval_start)
        db_start = time.perf_counter()
        tool_result = executor.execute(plan)
        _record_timing(timings, "db", db_start)
        synth_start = time.perf_counter()
        response = synthesizer.synthesize(plan, tool_result, query)
        _record_timing(timings, "synthesis", synth_start)
        _attach_db_breakdown(response, tool_result)
        return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)

    llm_start = time.perf_counter()
    raw = _call_llm([
        {"role": "system", "content": _planner_prompt(query, context)},
        {"role": "user", "content": query},
    ])
    _record_timing(timings, "llm", llm_start)
    llm_plan = _parse_plan(raw["choices"][0]["message"]["content"])
    if not llm_plan:
        raise ValidationError("Planner returned no valid plan.")
    if (llm_plan.get("tool") or llm_plan.get("task_type")) == "clarify":
        raise ValidationError("Planner requested clarification without a blocking ambiguity.")

    retrieval_start = time.perf_counter()
    plan = skeleton.merge_llm_plan(llm_plan)
    plan = validator.validate_and_fix_plan(plan)
    validator.validate(plan)
    _record_timing(timings, "retrieval", retrieval_start)

    if plan.get("tool") == "answer":
        text = str(plan.get("text") or plan.get("answer") or plan.get("content") or "").strip()
        if not text:
            try:
                llm_start = time.perf_counter()
                text = _call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except Exception as exc:
                text = f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"
        response = {
            "intent": "chat_qa",
            "mode": "answer",
            "content": text,
            "markdown": text,
            "sources": [],
            "metadata": {"answer_mode": "fallback_llm" if text.startswith("I could not generate") else "planner_text"},
        }
        return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)

    db_start = time.perf_counter()
    tool_result = executor.execute(plan)
    _record_timing(timings, "db", db_start)
    synth_start = time.perf_counter()
    response = synthesizer.synthesize(plan, tool_result, query)
    _record_timing(timings, "synthesis", synth_start)
    _attach_db_breakdown(response, tool_result)
    return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)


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
    timings=None,
) -> dict:
    """Multi-task pipeline: decompose, schedule, execute, unify."""

    ctx = MultiTaskContext(
        original_query=query,
        sub_questions=sub_questions,
        session_key=session_key,
    )

    route_start = time.perf_counter()
    capability_decision = _capability_router.decide(query)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)
    retrieval_start = time.perf_counter()
    hints = retriever.extract_hints(query, include_patterns=capability_decision.requires_sql)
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
        return {
            "intent": "chat_qa",
            "mode": "chat_qa",
            "content": "I could not process any of your questions.",
            "sources": [],
        }

    normalized = result_normalizer.normalize_multi(payloads)
    response = synthesizer.synthesize_multi(normalized)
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
