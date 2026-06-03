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
from .deepseek_http_client import post_chat_completions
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
load_backend_env()
_retriever = None
_validator = None
_executor = None
_synthesizer = None
_followup_summarizer = None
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
_gene_extractor = None
_llm_plan_gen = None
_cross_validator = None
_slot_validator = None
_empty_recovery = None
_HELP_DOC_PATH = Path(__file__).resolve().parents[2] / "public" / "RAGdictionary" / "text-to-structure.md"
_LLM_REQUEST_TIMEOUT_SECONDS = 30
def compact_text(text: str | None) -> str:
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
def _should_clarify_entity(entity_hints: dict) -> bool:
    return bool(_clarification_gate._ambiguous_species_candidates(entity_hints))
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
        "clarification_type": "slot",
        "clarification_options": _clarification_options_from_candidates(decision.candidates),
        "suggestion_groups": _build_suggestion_groups(decision.candidates),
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
    response = post_chat_completions(
        base_url=base,
        api_key=key,
        payload={"model": model, "messages": messages, "temperature": 0.1, "response_format": {"type": "json_object"}},
        timeout=_LLM_REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()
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
def _get_followup_summarizer() -> AnswerSummarizer:
    global _followup_summarizer
    _followup_summarizer = _followup_summarizer or AnswerSummarizer()
    return _followup_summarizer
def _attach_followup_questions(response: dict, question: str, context: dict | None = None) -> dict:
    if response.get("clarification_needed") or response.get("mode") == "clarify":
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
    questions = _get_followup_summarizer().generate_followup_questions(payload)
    if questions:
        response["followup_questions"] = questions
    return response
    response.raise_for_status()
    return response.json()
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
def _planner_prompt(query: str, context: dict):
    return f"""You are the structured planner for an RNAi pesticide database.
Return one JSON object only. Do not return SQL.

Supported task_type/tool values:
- database_query / sql_query for factual database queries
- navigate / open_table for opening a frontend data table
- answer / answer for conceptual explanations

Do not request clarification.

For sql_query use these fields:
- tables: list of valid table names (sigs, higs, migs, vigs, others)
- filters: list of {{"column": "...", "operator": "=", "value": "..."}} dicts
- select: list of column names to return
- aggregations: list of {{"function": "COUNT|AVG|MAX|MIN|SUM", "column": "...", "alias": "..."}} dicts
- group_by: list of column names to group results by
- order_by: list of {{"column": "...", "direction": "ASC|DESC"}} dicts
- limit: integer max rows

Rules for different query types:
- COUNT queries: use aggregations=[{{"function":"COUNT","column":"*","alias":"count"}}], limit=1
- COMPARE queries: use group_by to distinguish the compared groups (e.g. group_by=["RNA Type"] or group_by=["Target Pest"])
  and aggregations=[{{"function":"COUNT","column":"*","alias":"count"}}]
- RANK/TOP queries: use aggregations + group_by + order_by + limit
- LIST queries: use select with relevant columns, no aggregations
- ANALYTICAL queries (average, correlation, trend): use appropriate aggregations like AVG, MAX, MIN

Knockdown Efficiency is categorical: High, Medium, Low, N/A.
Valid columns vary by table. Use context to determine available columns.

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
def _route_request(query: str, session_key: str, decomposer, retriever) -> tuple[str, dict | None]:
    """Route the request to the appropriate handler path.
    
    Returns:
        (route_type, data) where route_type is one of:
        - "product_help": data is the context dict
        - "multi_task": data is list of sub_questions
        - "single_task": data is None
    """
    # Check for product help queries
    if _is_product_help_query(query):
        route_start = time.perf_counter()
        help_intent = retriever.route_intent(query)[0]
        hints = retriever.extract_hints(query, include_patterns=False)
        context = retriever.retrieve(query, help_intent, hints)
        context["help_reference"] = _load_help_reference()
        return "product_help", context
    
    # Check for multi-task queries
    if decomposer.is_multi_task(query):
        sub_questions = decomposer.decompose(query)
        if len(sub_questions) > 1:
            return "multi_task", sub_questions
    
    return "single_task", None


def _handle_product_help(query: str, context: dict, timings: dict) -> dict:
    """Handle product help queries by generating an LLM answer."""
    try:
        llm_start = time.perf_counter()
        text = _call_answer_llm(query, context)
        _record_timing(timings, "llm", llm_start)
    except Exception as exc:
        log.warning("[ai_service] product help LLM failed: %s", exc)
        text = "I could not generate a help answer right now."
    response = {
        "intent": "chat_qa",
        "mode": "answer",
        "content": text,
        "markdown": text,
        "sources": [],
        "metadata": {"answer_mode": "product_help"},
    }
    return _attach_followup_questions(response, query, context)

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
    retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer, gene_extractor, llm_plan_gen, cross_validator, slot_validator, empty_recovery = _components()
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
            return _attach_timings({
                "intent": "chat_qa",
                "mode": "clarify",
                "content": message,
                "markdown": message,
                "sources": [],
                "clarification_needed": True,
                "clarification_reason": "pending_clarification_expired",
            }, timings, total_start)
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
            response = {
                "intent": "chat_qa",
                "mode": "answer",
                "content": text,
                "markdown": text,
                "sources": [],
                "metadata": {"answer_mode": "product_help"},
            }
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
        }, timings, total_start)
    except Exception as exc:
        log.exception("[ai_service] get_ai_response failed")
        return _attach_timings({"intent": "chat_qa", "mode": "chat_qa", "content": "I encountered an error while processing your request.", "sources": [], "retry_query": query}, timings, total_start)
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
    if capability_decision.capability in {"product_help", "concept_answer"}:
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
        return _attach_timings(_attach_followup_questions(response, query, context), timings)

    if capability_decision.capability == "frontend_navigation":
        routes = capability_decision.tables or hints.get("table_hints", [])
        return _attach_timings({
            "intent": "ui_route", "mode": "ui_route",
            "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            "route_intents": routes, "sources": [],
            "metadata": {
                "capability": capability_decision.capability,
                "capability_reason": capability_decision.reason,
                "requires_sql": capability_decision.requires_sql,
            },
        }, timings)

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
    ctx.conversation_history = conversation_history or []
    ctx.timings = timings or _new_timings()

    # Stage 2b: CapabilityRouter.route (for internal routing)
    retrieval_start = time.perf_counter()
    capability = _capability_router.route(query, hints)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 3: Slot binding
    retrieval_start = time.perf_counter()
    bound_slots = hints.get("bound_slots") or _slot_binder.bind(query, hints, capability)
    hints["bound_slots"] = bound_slots
    ctx.bound = bound_slots
    if bound_slots.trusted_species:
        hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
        hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
    _record_timing(timings, "retrieval", retrieval_start)

    # Stage 4: Semantic IR
    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    hints["capability_result"] = capability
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
        # LLM failed -- fallback to concept answer
        retrieval_start = time.perf_counter()
        context = retriever.retrieve(query, intent, hints)
        _record_timing(timings, "retrieval", retrieval_start)
        try:
            llm_start = time.perf_counter()
            text = _call_answer_llm(query, context)
            _record_timing(timings, "llm", llm_start)
        except Exception as exc:
            text = f"I could not generate an answer right now. ({str(exc)[:100]})"
        response = {
            "intent": "chat_qa", "mode": "answer",
            "content": text, "markdown": text, "sources": [],
            "metadata": {
                "answer_mode": "llm_plan_fallback",
                "reason": "; ".join(ctx.llm_plan_errors or ["unknown"]),
            },
        }
        return _attach_timings(_attach_followup_questions(response, query, context), timings)

    # Handle non-SQL plans from LLM
    if ctx.llm_plan.get("tool") == "answer":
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
            "metadata": {"answer_mode": "llm_plan_text"},
        }
        return _attach_timings(_attach_followup_questions(response, query, context), timings)

    if ctx.llm_plan.get("tool") == "open_table":
        routes = ctx.llm_plan.get("routes") or ctx.llm_plan.get("tables") or []
        return _attach_timings({
            "intent": "ui_route", "mode": "ui_route",
            "content": "Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            "route_intents": routes, "sources": [],
        }, timings)

    if ctx.llm_plan.get("tool") == "clarify":
        message = ctx.llm_plan.get("message") or "Could you clarify your question?"
        return _attach_timings({
            "intent": "chat_qa", "mode": "clarify",
            "content": message, "markdown": message, "sources": [],
            "clarification_needed": True,
        }, timings)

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
    tool_result = executor.execute(ctx.validated_plan)
    ctx.execution_result = tool_result
    _record_timing(timings, "db", db_start)

    # Empty result recovery
    if _empty_recovery.recover(ctx):
        return _attach_timings(ctx.response, timings)

    # Stage 9: Synthesize response
    synth_start = time.perf_counter()
    response = synthesizer.synthesize(ctx.validated_plan, tool_result, query, conversation_history=ctx.conversation_history)
    _record_timing(timings, "synthesis", synth_start)

    # Attach plan metadata
    response.setdefault("metadata", {})
    response["metadata"]["plan_summary"] = {
        "tool": ctx.validated_plan.get("tool"),
        "task_type": ctx.validated_plan.get("task_type"),
        "tables": list(ctx.validated_plan.get("tables") or []),
        "filters": list(ctx.validated_plan.get("filters") or []),
    }
    if ctx.slot_fixes:
        response["metadata"]["slot_fixes"] = ctx.slot_fixes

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

