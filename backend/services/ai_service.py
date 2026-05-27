"""Hybrid RAG orchestrator for the RNAi database assistant."""

from __future__ import annotations

import json
import os
import re
import traceback
from copy import deepcopy

import requests

from runtime_env import load_backend_env
from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

from .hybrid_retriever import HybridRetriever
from .plan_validator import PlanValidator, ValidationError
from .pending_clarification_store import PendingClarificationStore
from .response_synthesizer import ResponseSynthesizer
from .tool_executor import ToolExecutor

load_backend_env()

_retriever = None
_validator = None
_executor = None
_synthesizer = None
_pending_store = PendingClarificationStore()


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


def _replace_placeholders(node, bindings: dict[str, str]):
    if isinstance(node, dict):
        return {key: _replace_placeholders(value, bindings) for key, value in node.items()}
    if isinstance(node, list):
        return [_replace_placeholders(item, bindings) for item in node]
    if isinstance(node, str):
        result = node
        for key, value in bindings.items():
            result = result.replace(f"{{{key}}}", str(value))
        return result
    return node


def _extract_clarification_candidates(entity_hints: dict) -> list[dict]:
    candidates = []
    for bucket_name in ("species_candidates", "order_candidates", "entity_candidates"):
        for item in entity_hints.get(bucket_name) or []:
            canonical = item.get("canonical_name") or item.get("scientific_name") or item.get("resolved_name")
            if not canonical:
                continue
            candidates.append(
                {
                    "label": canonical,
                    "value": canonical,
                    "aliases": list(item.get("aliases") or []),
                    "entity_type": item.get("entity_type") or "species",
                    "score": float(item.get("score") or 0.0),
                }
            )
    unique = []
    seen = set()
    for candidate in sorted(candidates, key=lambda item: (-item["score"], item["label"])):
        key = (candidate["entity_type"], candidate["value"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def _match_clarification_choice(query: str, pending: dict) -> dict | None:
    query_norm = re.sub(r"\s+", "", str(query or "").strip().lower())
    for candidate in pending.get("candidates", []):
        terms = [candidate.get("label"), candidate.get("value"), *candidate.get("aliases", [])]
        for term in terms:
            term_norm = re.sub(r"\s+", "", str(term or "").strip().lower())
            if term_norm and term_norm in query_norm:
                return candidate
    return None


def _pending_message(pending: dict) -> str:
    options = [candidate.get("label") or candidate.get("value") for candidate in pending.get("candidates", [])[:3]]
    if options:
        return "Please clarify: " + " / ".join(options)
    return "Please clarify the ambiguous entity."


def _should_clarify_entity(entity_hints: dict) -> bool:
    species = entity_hints.get("species_candidates") or []
    if len(species) >= 2:
        return True
    orders = entity_hints.get("order_candidates") or []
    return len(orders) >= 2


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
        timeout=60,
    )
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
        timeout=60,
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
- clarify / clarify when needed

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
    global _retriever, _validator, _executor, _synthesizer
    _retriever = _retriever or HybridRetriever()
    _validator = _validator or PlanValidator()
    _executor = _executor or ToolExecutor()
    _synthesizer = _synthesizer or ResponseSynthesizer()
    return _retriever, _validator, _executor, _synthesizer


def get_ai_response(messages: list[dict], session_key: str = "default") -> dict:
    key, _, _ = _api_config()
    if not key:
        return {"intent": "chat_qa", "mode": "chat_qa", "content": "Please configure the AI API key.", "sources": []}
    query = str((messages[-1] if messages else {}).get("content", "")).strip()
    if not query:
        return {"intent": "chat_qa", "mode": "chat_qa", "content": "I did not receive a question.", "sources": []}

    retriever, validator, executor, synthesizer = _components()
    try:
        pending = _pending_store.get_open(session_key)
        if pending:
            choice = _match_clarification_choice(query, pending)
            if choice:
                bindings = {pending.ambiguous_slot: choice["value"]}
                plan = _replace_placeholders(deepcopy(pending.candidate_plan), bindings)
                plan = validator.validate_and_fix_plan(plan)
                validator.validate(plan)
                _pending_store.resolve(session_key)
                return synthesizer.synthesize(plan, executor.execute(plan), pending.original_query)
            if _is_continue_query(query):
                return {
                    "intent": "chat_qa",
                    "mode": "clarify",
                    "content": _pending_message(
                        {
                            "candidates": pending.candidates,
                        }
                    ),
                    "sources": [],
                    "clarification_needed": True,
                    "clarification_candidates": pending.candidates,
                }
            _pending_store.clear(session_key)

        intent, route_hints = retriever.route_intent(query)
        hints = retriever.extract_hints(query)
        hints.update(route_hints)
        context = retriever.retrieve(query, intent, hints)

        clarification_candidates = _extract_clarification_candidates(hints.get("entity_hints", {}))
        pattern_candidates = list(hints.get("pattern_candidates") or [])
        if _should_clarify_entity(hints.get("entity_hints", {})) and pattern_candidates:
            best_pattern = pattern_candidates[0].get("pattern") or {}
            slot_name = None
            for slot in best_pattern.get("slots") or []:
                if slot.get("required") and slot.get("entity_type") in {"species", "pest_order"}:
                    slot_name = slot.get("name")
                    break
            if slot_name and clarification_candidates:
                pending_item = _pending_store.set_open(
                    session_key,
                    original_query=query,
                    ambiguous_slot=slot_name,
                    candidate_plan=dict(best_pattern.get("plan_template") or {}),
                    candidates=clarification_candidates[:3],
                )
                return {
                    "intent": "chat_qa",
                    "mode": "clarify",
                    "content": _pending_message({"candidates": pending_item.candidates}),
                    "sources": [],
                    "clarification_needed": True,
                    "clarification_candidates": pending_item.candidates,
                }

        raw = _call_llm([{"role": "system", "content": _planner_prompt(query, context)}, {"role": "user", "content": query}])
        plan = _parse_plan(raw["choices"][0]["message"]["content"])
        if not plan:
            raise ValidationError("Planner returned no valid plan.")
        plan = validator.validate_and_fix_plan(plan)
        validator.validate(plan)
        if plan.get("tool") == "answer":
            text = str(plan.get("text") or plan.get("answer") or plan.get("content") or "").strip()
            if not text:
                try:
                    text = _call_answer_llm(query, context)
                except Exception as exc:
                    text = f"I could not generate a conceptual answer right now. ({str(exc)[:100]})"
            return {
                "intent": "chat_qa",
                "mode": "answer",
                "content": text,
                "markdown": text,
                "sources": [],
                "metadata": {"answer_mode": "fallback_llm" if text.startswith("I could not generate") else "planner_text"},
            }
        return synthesizer.synthesize(plan, executor.execute(plan), query)
    except ValidationError as exc:
        fallback_plan = _fallback_plan(query)
        if fallback_plan:
            try:
                fallback_plan = validator.validate_and_fix_plan(fallback_plan)
                validator.validate(fallback_plan)
                return synthesizer.synthesize(fallback_plan, executor.execute(fallback_plan), query)
            except Exception:
                pass
        return {"intent": "chat_qa", "mode": "clarify", "content": f"The requested action could not be validated: {exc}", "sources": [], "validation_error": str(exc)}
    except Exception as exc:
        traceback.print_exc()
        return {"intent": "chat_qa", "mode": "chat_qa", "content": f"I encountered an error while processing your request. ({str(exc)[:100]})", "sources": [], "error": str(exc)}
