"""Hybrid RAG orchestrator for the RNAi database assistant.

PlanGenerationPipeline owns request planning, including single-vs-multi
decomposition. Runtime execution dispatches validated plans only.
"""
from __future__ import annotations
import logging
import time
from uuid import uuid4
from config import ASSISTANT_V15_ENABLED, ASSISTANT_V16_ENABLED
from runtime_env import get_plan_graph_max_workers, load_backend_env
from .capability_router import CapabilityRouter
from .assistant_clarification import (
    capability_clarification_options,
    is_continue_query,
    match_clarification_choice,
    pending_message,
)
from .assistant_help import api_config, call_answer_llm, is_product_help_query, load_help_reference
from .assistant_runtime_guards import AssistantCapacityError
from .hybrid_retriever import HybridRetriever, IntentRoute
from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_schema_index,
    get_shared_value_index,
)
from .plan_validator import ValidationError
from .pending_clarification_store import PendingClarificationStore
from .response_synthesizer import ResponseSynthesizer
from .result_normalizer import ResultNormalizer
from .tool_executor import ToolExecutor
from .trusted_slot_binder import TrustedSlotBinder
from .gene_extractor import GeneExtractor
from .empty_result_recovery import EmptyResultRecovery
from .error_recovery_advisor import ErrorRecoveryAdvisor
from .evidence_workflow_v15 import EvidenceWorkflow
from .v16 import EvidenceWorkflowV16, SESSION_STORE, V16Router, V16WorkflowError
from .pipeline_context import PipelineContext
from .plan_generation_pipeline import PlanGenerationPipeline
from .plan_graph_executor import PlanGraphExecutor
from .analytic_intent import AnalyticIntentResolver
from .contracts import (
    AnswerResponse,
    ClarificationResponse,
    ErrorResponse,
    NavigationResponse,
    PlanProposal,
    ValidatedPlan,
)
from .contracts.plan import SchemaLookupInput, SchemaSubplan
load_backend_env()



def _api_config():
    return api_config()


_retriever = None
_executor = None
_synthesizer = None
_pending_store = PendingClarificationStore()
log = logging.getLogger(__name__)
_result_normalizer = None
_capability_router = CapabilityRouter()
_v16_router = V16Router(_capability_router)
_slot_binder = TrustedSlotBinder()
_analytic_intent_resolver = AnalyticIntentResolver()
_gene_extractor = None
_empty_recovery = None
_error_recovery_advisor = None
_plan_generation_pipeline = None
_plan_graph_executor = None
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
def _plan_summary_from_plan(plan: dict | PlanProposal | ValidatedPlan | None) -> dict:
    if isinstance(plan, ValidatedPlan):
        plan = plan.subplan.model_dump(mode="python")
    elif isinstance(plan, PlanProposal):
        if not plan.subplans:
            return {}
        plan = plan.subplans[0].model_dump(mode="python")
    if not isinstance(plan, dict):
        return {}
    summary: dict = {}
    input_obj = plan.get("input") if isinstance(plan.get("input"), dict) else {}
    for key in ("tool", "intent"):
        value = plan.get(key)
        if value not in (None, ""):
            summary["task_type" if key == "intent" else key] = value
    if input_obj.get("limit") is not None:
        summary["limit"] = input_obj["limit"]
    tables = [str(item).strip() for item in (input_obj.get("tables") or []) if str(item).strip()]
    if tables:
        summary["tables"] = tables
    filters = [dict(item) for item in (input_obj.get("filters") or []) if isinstance(item, dict)]
    if filters:
        summary["filters"] = filters
    select = [str(item).strip() for item in (input_obj.get("select") or []) if str(item).strip()]
    if select:
        summary["select"] = select
    group_by = [str(item).strip() for item in (input_obj.get("group_by") or []) if str(item).strip()]
    if group_by:
        summary["group_by"] = group_by
    order_by = [dict(item) for item in (input_obj.get("order_by") or []) if isinstance(item, dict)]
    if order_by:
        summary["order_by"] = order_by
    aggregations = [dict(item) for item in (input_obj.get("aggregations") or []) if isinstance(item, dict)]
    if aggregations:
        summary["aggregations"] = aggregations
    compare_contract = input_obj.get("compare_contract")
    if compare_contract:
        summary["compare_contract"] = dict(compare_contract)
    return summary


def _semantic_ir_summary(semantic_ir) -> dict:
    if semantic_ir is None:
        return {}
    if isinstance(semantic_ir, dict):
        summary = dict(semantic_ir)
        if "route" not in summary and "capability" in summary:
            summary["route"] = summary.get("capability")
        return summary
    summary: dict = {}
    for key in ("route", "capability", "requires_sql", "route_confidence", "blocking_reason", "shape", "scope_policy", "output_mode"):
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


def _semantic_route_name(semantic_ir, fallback_capability: str = "") -> str:
    if semantic_ir is None:
        return str(fallback_capability or "")
    if isinstance(semantic_ir, dict):
        route = str(semantic_ir.get("route") or "")
        capability = str(semantic_ir.get("capability") or "")
        requires_sql = bool(semantic_ir.get("requires_sql", False))
    else:
        route = str(getattr(semantic_ir, "route", "") or "")
        capability = str(getattr(semantic_ir, "capability", "") or "")
        requires_sql = bool(getattr(semantic_ir, "requires_sql", False))
    if route and route != "database_query":
        return route
    if capability == "lookup_schema":
        return "lookup_schema"
    if capability and capability != "database_query" and not requires_sql:
        return capability
    if route:
        return route
    return capability or str(fallback_capability or "")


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
        "database_query": "data.query_records",
        "concept_answer": "assistant.answer_concept",
        "product_help": "assistant.answer_concept",
        "frontend_navigation": "ui.open_table",
        "ambiguous_capability": "assistant.clarify",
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


def _validation_error_response(query: str, ctx: PipelineContext, timings: dict | None, reason: str) -> ErrorResponse:
    plan_generation = dict(getattr(ctx, "plan_generation_trace", None) or {})
    return ErrorResponse(
        contract_version="2.0",
        request_id=ctx.request_id,
        code="VALIDATION_ERROR",
        message="I could not produce a validated database plan for this request.",
        retryable=False,
        metadata={
            "reason": reason,
            "failure_reason": plan_generation.get("failure_reason") or reason,
            "validation_errors": list(getattr(ctx, "validation_errors", None) or []),
            "plan_generation": plan_generation,
            "timings": dict(timings or {}),
            "plan_summary": _plan_summary_from_plan(ctx.validated_plan or ctx.llm_plan),
        },
    )


def _plan_only_response(ctx: PipelineContext, query: str, timings: dict | None, status: str = "success") -> AnswerResponse:
    return AnswerResponse(
        contract_version="2.0",
        request_id=ctx.request_id,
        content="Plan generation complete.",
        markdown="Plan generation complete.",
        metadata={
            "plan_only": True,
            "status": status,
            "plan_summary": _plan_summary_from_plan(ctx.llm_plan),
            "plan_generation": dict(getattr(ctx, "plan_generation_trace", None) or {}),
            "timings": dict(timings or {}),
        },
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


def _answer_non_database_stream(
    query: str,
    capability_decision,
    retriever,
    hints: dict,
    request_id: str,
    timings: dict | None,
):
    yield {"type": "status", "status": "Generating answer", "detail": "Using domain knowledge to answer your question."}
    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    context = retriever.retrieve(query, _intent_for_decision(capability_decision), hints)
    if not isinstance(context, dict):
        context = {}
    if capability_decision.capability == "product_help":
        context["help_reference"] = load_help_reference()
    _record_timing(timings, "retrieval", retrieval_start)
    try:
        llm_start = time.perf_counter()
        text = call_answer_llm(query, context)
        _record_timing(timings, "llm", llm_start)
    except AssistantCapacityError as exc:
        err = ErrorResponse(
            contract_version="2.0",
            request_id=request_id,
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            metadata={"failure_category": "llm_failure", **dict(exc.metadata)},
        )
        yield {"type": "result", "data": err}
        return
    except Exception as exc:
        text = f"I could not generate an answer right now. ({str(exc)[:100]})"
    response = AnswerResponse(
        contract_version="2.0",
        request_id=request_id,
        content=text,
        markdown=text,
        metadata={"capability": capability_decision.capability, "tool": "assistant.answer_concept", "timings": dict(timings or {})},
    )
    yield {"type": "content", "content": text}
    yield {"type": "result", "data": response}


def _schema_lookup_stream(
    query: str,
    semantic_ir,
    retriever,
    executor,
    synthesizer,
    request_id: str,
    timings: dict | None,
    *,
    hints: dict,
    conversation_history=None,
):
    yield {"type": "status", "status": "Looking up schema", "detail": "Retrieving table and column metadata."}
    retrieval_start = time.perf_counter()
    hints["semantic_ir"] = semantic_ir
    context = retriever.retrieve(query, IntentRoute.QUERY, hints)
    if not isinstance(context, dict):
        context = {}
    _record_timing(timings, "retrieval", retrieval_start)

    tables = list(getattr(semantic_ir, "tables", None) or hints.get("table_hints") or [])
    subplan = SchemaSubplan(
        subplan_id="p1",
        question=query,
        dependency="independent",
        depends_on=(),
        tool="data.lookup_schema",
        intent="lookup",
        input=SchemaLookupInput(task_type="lookup", tables=tuple(tables)),
    )
    plan = ValidatedPlan.from_subplan(
        request_id=request_id,
        subplan=subplan,
        trusted_slot_coverage=1.0,
        trusted_filters=[],
    )

    yield {"type": "tool", "tool": "data.lookup_schema", "summary": f"Schema lookup on {', '.join(tables) if tables else 'all tables'}"}
    db_start = time.perf_counter()
    tool_result = executor.execute(plan)
    _record_timing(timings, "db", db_start)

    response = synthesizer.synthesize(plan, tool_result, query, conversation_history=conversation_history)
    response = response.model_copy(
        update={
            "metadata": {
                **response.metadata,
                "timings": dict(timings or {}),
                "plan_generation": {
                    "route": "lookup_schema",
                    "semantic_ir": _semantic_ir_summary(semantic_ir),
                    "status": "direct_lookup",
                },
            }
        }
    )
    yield {"type": "content", "content": getattr(response, "markdown", None) or getattr(response, "content", "")}
    yield {"type": "result", "data": response}


def _components():
    global _retriever, _executor, _synthesizer, _result_normalizer, _gene_extractor, _empty_recovery, _error_recovery_advisor, _plan_generation_pipeline, _plan_graph_executor
    schema_index = get_shared_schema_index()
    entity_index = get_shared_entity_index()
    value_index = get_shared_value_index()
    _retriever = _retriever or HybridRetriever(
        schema_index=schema_index,
        entity_index=entity_index,
        value_index=value_index,
    )
    _executor = _executor or ToolExecutor()
    _synthesizer = _synthesizer or ResponseSynthesizer()
    _result_normalizer = _result_normalizer or ResultNormalizer()
    _gene_extractor = _gene_extractor or GeneExtractor()
    _error_recovery_advisor = _error_recovery_advisor or ErrorRecoveryAdvisor()
    _empty_recovery = _empty_recovery or EmptyResultRecovery(
        executor=_executor,
        error_recovery=_error_recovery_advisor,
    )
    _plan_generation_pipeline = _plan_generation_pipeline or PlanGenerationPipeline()
    _plan_graph_executor = _plan_graph_executor or PlanGraphExecutor(_executor, max_workers=get_plan_graph_max_workers())
    return (
        _retriever,
        _executor,
        _synthesizer,
        _result_normalizer,
        _gene_extractor,
        _empty_recovery,
        _plan_generation_pipeline,
        _plan_graph_executor,
    )


def get_ai_response_stream(messages, session_key="default", plan_only=False, request_id=None):
    """SSE streaming version. Delegates to run_ai_pipeline()."""
    yield from run_ai_pipeline(messages, session_key, plan_only, request_id=request_id)



def run_ai_pipeline(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    _v16_locked_state=None,
):
    """Unified pipeline generator. Yields PipelineEvent dicts.

    Events:
      {"type": "status", "status": ..., "detail": ...}
      {"type": "tool",    "tool": ...,    "summary": ...}
      {"type": "judge",   "summary": ...}
      {"type": "content", "content": ...}
      {"type": "error",   "content": ...}
      {"type": "result",  "data": ...}      # always emitted on completion
    """
    total_start = time.perf_counter()
    request_id = str(request_id or uuid4())
    timings = _new_timings()
    key, _, _ = _api_config()
    if not key:
        err = ErrorResponse(contract_version="2.0", request_id=request_id, code="API_KEY_MISSING", message="Please configure the AI API key.", retryable=False)
        yield {"type": "result", "data": err}
        return

    current_message = messages[-1] if messages else {}
    query = str(current_message.get("content", "")).strip()
    is_clarification_choice = bool(current_message.get("clarification_choice"))
    conversation_history = [
        m for m in (messages[:-1] if len(messages) > 1 else [])
        if m.get("role") and m.get("content")
    ]
    if not query:
        err = ErrorResponse(contract_version="2.0", request_id=request_id, code="EMPTY_QUESTION", message="I did not receive a question.", retryable=False)
        yield {"type": "result", "data": err}
        return

    if ASSISTANT_V16_ENABLED and not plan_only and _v16_locked_state is None:
        with SESSION_STORE.request(session_key) as locked_state:
            yield from run_ai_pipeline(
                messages,
                session_key,
                plan_only,
                request_id=request_id,
                _v16_locked_state=locked_state,
            )
        return

    if ASSISTANT_V16_ENABLED and not plan_only:
        route_started = time.perf_counter()
        v16_decision = _v16_router.route(query)
        timings["route"] = round((time.perf_counter() - route_started) * 1000, 2)
        v16_workflow = None
        v16_route_resolution = None
        v16_mixed_answer_parts = ()
        if v16_decision.route == "clarification_candidate":
            yield {"type": "status", "status": "Resolving route", "detail": "Checking whether this needs an answer, evidence, mixed handling, or clarification."}
            try:
                v16_workflow = EvidenceWorkflowV16()
                resolution, resolution_raw = v16_workflow.resolve_route(
                    query,
                    v16_decision,
                    _v16_locked_state,
                )
                v16_route_resolution = {
                    "output": resolution.model_dump(mode="json"),
                    "raw": resolution_raw,
                }
            except V16WorkflowError as exc:
                err = ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code=exc.failure.code,
                    message=exc.failure.message,
                    retryable=exc.failure.stage in {"capacity", "tool"},
                    metadata={"pipeline": "v16_route_resolution", "failure": exc.failure.model_dump(mode="json")},
                )
                yield {"type": "result", "data": err}
                return
            except Exception as exc:
                log.exception("[ai_service] v16 route resolution failed")
                err = ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code="V16_ROUTE_RESOLUTION_FAILED",
                    message="The v16 route resolver could not classify this request.",
                    retryable=True,
                    metadata={"pipeline": "v16_route_resolution", "reason": str(exc)[:300]},
                )
                yield {"type": "result", "data": err}
                return
            if resolution.resolved_route == "clarify":
                response = ClarificationResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    message=resolution.clarification_question or "Please clarify your question.",
                    metadata={"pipeline": "v16_route_resolution", "route": v16_decision.model_dump(mode="json"), "route_resolution": v16_route_resolution},
                )
                yield {"type": "result", "data": response}
                return
            if resolution.resolved_route == "answer":
                v16_decision = v16_decision.model_copy(update={
                    "route": "answer",
                    "answer_parts": resolution.answer_parts or (query,),
                    "evidence_parts": (),
                    "reason": f"planner_route_resolution:{resolution.reason}",
                    "confidence": "medium",
                })
            else:
                v16_mixed_answer_parts = resolution.answer_parts if resolution.resolved_route == "mixed" else ()
                v16_decision = v16_decision.model_copy(update={
                    "route": "evidence",
                    "answer_parts": (),
                    "evidence_parts": resolution.evidence_parts or (query,),
                    "reason": f"planner_route_resolution:{resolution.reason}",
                    "confidence": "medium",
                })
        if v16_decision.route == "answer":
            yield {"type": "status", "status": "Generating answer", "detail": "Using model knowledge without database tools."}
            answer_query = " ".join(v16_decision.answer_parts)
            try:
                text = call_answer_llm(answer_query, {
                    "pipeline": "v16_answer",
                    "source_policy": "model_knowledge",
                    "database_used": False,
                })
            except AssistantCapacityError as exc:
                err = ErrorResponse(
                    contract_version="2.0", request_id=request_id,
                    code=exc.code, message=exc.message, retryable=exc.retryable,
                    metadata={"pipeline": "v16_answer", **dict(exc.metadata)},
                )
                yield {"type": "result", "data": err}
                return
            response = AnswerResponse(
                contract_version="2.0",
                request_id=request_id,
                content=text,
                markdown=text,
                metadata={
                    "pipeline": "v16_answer",
                    "terminal": "answer",
                    "source_policy": "model_knowledge",
                    "route": v16_decision.model_dump(mode="json"),
                    "route_resolution": v16_route_resolution,
                },
            )
            yield {"type": "content", "content": text}
            yield {"type": "result", "data": response}
            return
        if v16_decision.route == "evidence":
            yield {"type": "status", "status": "Planning evidence retrieval", "detail": "Using the v16 evidence workflow."}
            try:
                concept_text = ""
                if v16_mixed_answer_parts:
                    concept_text = call_answer_llm(
                        " ".join(v16_mixed_answer_parts),
                        {
                            "pipeline": "v16_answer",
                            "source_policy": "model_knowledge",
                            "database_used": False,
                        },
                    )
                evidence_query = " ".join(v16_decision.evidence_parts)
                result = (v16_workflow or EvidenceWorkflowV16()).run(
                    evidence_query,
                    request_id=request_id,
                    session_state=_v16_locked_state,
                    route_ms=timings.get("route", 0.0),
                )
                SESSION_STORE.save(session_key, result.session_state)
                for item in result.evidence:
                    yield {
                        "type": "tool",
                        "tool": item.tool,
                        "subplan_id": item.tool_call_id,
                        "summary": item.summary,
                    }
                workflow_payload = result.model_dump(mode="json")
                if result.terminal == "clarification":
                    response = ClarificationResponse(
                        contract_version="2.0",
                        request_id=request_id,
                        message=result.answer.clarification_question or result.answer.answer,
                        metadata={"pipeline": "evidence_v16", "workflow": workflow_payload},
                    )
                else:
                    cited_ids = {eid for claim in result.answer.claims for eid in claim.evidence_ids}
                    combined_answer = (
                        f"{concept_text}\n\n{result.answer.answer}".strip()
                        if concept_text else result.answer.answer
                    )
                    response = AnswerResponse(
                        contract_version="2.0",
                        request_id=request_id,
                        content=combined_answer,
                        markdown=combined_answer,
                        sources=tuple(
                            {
                                "evidence_id": item.id,
                                "type": "database",
                                "executed_tables": list(item.executed_tables),
                            }
                            for item in result.evidence
                            if item.id in cited_ids
                        ),
                        metadata={
                            "pipeline": "v16_mixed" if concept_text else "evidence_v16",
                            "terminal": result.terminal,
                            "confidence": result.answer.confidence,
                            "limitations": list(result.answer.limitations),
                            "workflow": workflow_payload,
                            "route": v16_decision.model_dump(mode="json"),
                            "route_resolution": v16_route_resolution,
                        },
                    )
                    yield {"type": "content", "content": combined_answer}
                yield {"type": "result", "data": response}
                return
            except V16WorkflowError as exc:
                log.exception("[ai_service] v16 evidence workflow failed")
                if exc.checkpoint_state is not None:
                    SESSION_STORE.save(session_key, exc.checkpoint_state)
                err = ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code=exc.failure.code,
                    message=exc.failure.message,
                    retryable=exc.failure.stage in {"capacity", "tool"},
                    metadata={"pipeline": "evidence_v16", "failure": exc.failure.model_dump(mode="json")},
                )
                yield {"type": "result", "data": err}
                return
            except Exception as exc:
                log.exception("[ai_service] v16 evidence workflow failed")
                err = ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code="V16_EVIDENCE_WORKFLOW_FAILED",
                    message="The v16 evidence workflow could not complete this request.",
                    retryable=True,
                    metadata={"pipeline": "evidence_v16", "reason": str(exc)[:300]},
                )
                yield {"type": "result", "data": err}
                return

    if ASSISTANT_V15_ENABLED and not plan_only:
        yield {"type": "status", "status": "Planning evidence retrieval", "detail": "Using the v15 evidence workflow."}
        try:
            result = EvidenceWorkflow().run(query, request_id=request_id)
            for item in result.evidence:
                yield {
                    "type": "tool",
                    "tool": item.tool,
                    "subplan_id": item.tool_request_id,
                    "summary": item.summary,
                }
            if result.terminal == "clarification":
                response = ClarificationResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    message=result.answer.clarification_question or result.answer.answer,
                    metadata={"pipeline": "evidence_v15", "workflow": result.model_dump(mode="json")},
                )
            else:
                response = AnswerResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    content=result.answer.answer,
                    markdown=result.answer.answer,
                    sources=tuple(
                        {
                            "evidence_id": item.id,
                            "type": item.source.type,
                            "tables": list(item.source.tables),
                            "columns": list(item.source.columns),
                            "references": list(item.source.references),
                        }
                        for item in result.evidence
                        if item.id in set(result.answer.used_evidence_ids)
                    ),
                    metadata={
                        "pipeline": "evidence_v15",
                        "terminal": result.terminal,
                        "confidence": result.answer.confidence,
                        "limitations": list(result.answer.limitations),
                        "workflow": result.model_dump(mode="json"),
                    },
                )
                yield {"type": "content", "content": result.answer.answer}
            yield {"type": "result", "data": response}
            return
        except Exception as exc:
            log.exception("[ai_service] v15 evidence workflow failed")
            err = ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="EVIDENCE_WORKFLOW_FAILED",
                message="The evidence workflow could not complete this request.",
                retryable=True,
                metadata={"pipeline": "evidence_v15", "reason": str(exc)[:300]},
            )
            yield {"type": "result", "data": err}
            return

    yield {"type": "status", "status": "Analyzing question", "detail": "Checking intent and preparing retrieval."}

    (
        retriever, executor, synthesizer, result_normalizer,
        gene_extractor, empty_recovery, _plan_pipeline, _request_graph_executor,
    ) = _components()

    try:
        # -- Phase 0: Handle pending clarification --
        pending = _pending_store.get_open(session_key)
        if pending:
            yielded_any = False
            for event in _handle_pending_clarification_stream(
                query, pending, session_key, retriever,
                executor, synthesizer, result_normalizer, timings=timings, request_id=request_id,
            ):
                yielded_any = True
                yield event
            if yielded_any:
                return
            _pending_store.clear(session_key)
        elif is_clarification_choice:
            message = "The clarification request has expired. Please ask the original question again."
            yield {
                "type": "result",
                "data": ClarificationResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    message=message,
                    metadata={"reason": "pending_clarification_expired"},
                ),
            }
            return

        # -- Product help fast path --
        if is_product_help_query(query):
            yield {"type": "status", "status": "Generating help answer", "detail": "Retrieving documentation."}
            route_start = time.perf_counter()
            route_result = retriever.route_intent(query)
            help_intent = route_result[0] if isinstance(route_result, (list, tuple)) and route_result else str(route_result or "database_query")
            _record_timing(timings, "route", route_start)

            retrieval_start = time.perf_counter()
            hints = retriever.extract_hints(query)
            if not isinstance(hints, dict):
                hints = {}
            context = retriever.retrieve(query, help_intent, hints)
            _record_timing(timings, "retrieval", retrieval_start)
            if not isinstance(context, dict):
                context = {}
            context["help_reference"] = load_help_reference()

            try:
                llm_start = time.perf_counter()
                text = call_answer_llm(query, context)
                _record_timing(timings, "llm", llm_start)
            except AssistantCapacityError as exc:
                err = ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code=exc.code,
                    message=exc.message,
                    retryable=exc.retryable,
                    metadata={"failure_category": "llm_failure", **dict(exc.metadata)},
                )
                yield {"type": "result", "data": err}
                return
            except Exception as exc:
                text = f"I could not generate a help answer right now. ({str(exc)[:100]})"

            response = AnswerResponse(
                contract_version="2.0",
                request_id=request_id,
                content=text,
                markdown=text,
                metadata={"capability": "product_help", "tool": "assistant.answer_concept", "timings": dict(timings)},
            )
            yield {"type": "content", "content": text}
            yield {"type": "result", "data": response}
            return

        # -- Unified request planning pipeline --
        yield {"type": "status", "status": "Routing request", "detail": "Determining the best capability for your question."}
        for event in _execute_single_task_stream(
            query=query, session_key=session_key,
            retriever=retriever, executor=executor,
            synthesizer=synthesizer, result_normalizer=result_normalizer,
            conversation_history=conversation_history, timings=timings,
            plan_only=plan_only, request_id=request_id,
        ):
            yield event

    except AssistantCapacityError as exc:
        err = ErrorResponse(
            contract_version="2.0",
            request_id=request_id,
            code=exc.code,
            message=exc.message,
            retryable=exc.retryable,
            metadata={"failure_category": "capacity_failure" if exc.code.startswith("QUEUE_") else "llm_failure", **dict(exc.metadata)},
        )
        yield {"type": "result", "data": err}
    except ValidationError as exc:
        err = ErrorResponse(contract_version="2.0", request_id=request_id, code="INVALID_QUERY_PLAN", message=str(exc), retryable=False)
        yield {"type": "result", "data": err}
    except Exception as exc:
        log.exception("[ai_service] run_ai_pipeline failed")
        err = ErrorResponse(contract_version="2.0", request_id=request_id, code="INTERNAL_ERROR", message="I encountered an error while processing your request.", retryable=False)
        yield {"type": "result", "data": err}


def _execute_single_task_stream(
    query, session_key, retriever, executor, synthesizer,
    result_normalizer, selected_entity=None, forced_capability=None,
    conversation_history=None, timings=None, plan_only=False, request_id=None,
):
    """Generator version of _execute_single_task that yields SSE events."""
    request_id = str(request_id or uuid4())
    route_start = time.perf_counter()
    hints = retriever.extract_hints(query)
    if not isinstance(hints, dict):
        hints = {}
    capability_decision = _capability_router.decide(query, hints)
    if forced_capability in {"database_query", "concept_answer"}:
        capability_decision.capability = forced_capability
        capability_decision.requires_sql = forced_capability == "database_query"
        capability_decision.reason = f"user clarified {forced_capability}"
        hints.pop("capability_policy", None)
    intent = _intent_for_decision(capability_decision)
    _record_timing(timings, "route", route_start)
    ctx = PipelineContext.from_hints(query, hints)
    ctx.request_id = request_id
    ctx.decision = capability_decision
    ctx.route_prior = _capability_summary(capability_decision)
    ctx.conversation_history = conversation_history or []
    ctx.semantic_ir = _analytic_intent_resolver.resolve(query, hints)
    hints["semantic_ir"] = ctx.semantic_ir
    semantic_route = _semantic_route_name(ctx.semantic_ir, capability_decision.capability)
    if forced_capability in {"database_query", "concept_answer"}:
        semantic_route = forced_capability

    # -- Semantic routes --
    if semantic_route in {"product_help", "concept_answer"}:
        yield from _answer_non_database_stream(query, capability_decision, retriever, hints, request_id, timings)
        return

    if semantic_route == "lookup_schema":
        _, executor, synthesizer, result_normalizer, *_ = _components()
        yield from _schema_lookup_stream(
            query,
            ctx.semantic_ir,
            retriever,
            executor,
            synthesizer,
            request_id,
            timings,
            hints=hints,
            conversation_history=conversation_history,
        )
        return

    if semantic_route == "frontend_navigation":
        routes = capability_decision.tables or hints.get("table_hints", [])
        response = NavigationResponse(
            contract_version="2.0",
            request_id=request_id,
            routes=tuple(routes),
            message="Opening " + ", ".join(routes) + " page." if routes else "Opening the requested page.",
            metadata={"capability": capability_decision.capability, "tool": "ui.open_table"},
        )
        yield {"type": "result", "data": response}
        return

    if semantic_route == "ambiguous_capability" and not bool(getattr(ctx.semantic_ir, "requires_sql", False)):
        options = capability_clarification_options()
        _pending_store.set_open(session_key, original_query=query, ambiguous_slot="capability", candidates=[], clarification_type="capability", options=options, resume_strategy="forced_capability", pending_slot="capability", continuation_context={"reason_code": "ambiguous_capability"})
        response = ClarificationResponse(
            contract_version="2.0",
            request_id=request_id,
            message="Please clarify whether you want a database query or a conceptual answer.",
            options=tuple({"label": item["label"], "value": item["value"]} for item in options),
            metadata={"capability": capability_decision.capability, "tool": "assistant.clarify"},
        )
        yield {"type": "result", "data": response}
        return

    # -- Database query path --
    yield {"type": "status", "status": "Building query plan", "detail": "Analyzing your question and generating a structured query."}

    retrieval_start = time.perf_counter()
    hints["capability_decision"] = capability_decision

    try:
        bound = _slot_binder.bind(query, hints)
        hints["bound_slots"] = bound
        ctx.bound = bound
        ctx.trusted_constraints = _trusted_constraints_from_bound(bound)
        hints["trusted_constraints"] = ctx.trusted_constraints
    except Exception:
        pass

    _record_timing(timings, "retrieval", retrieval_start)

    semantic_start = time.perf_counter()
    hints["capability_decision"] = capability_decision
    hints["capability_result"] = capability_decision
    ctx.semantic_ir = _analytic_intent_resolver.resolve(query, hints)
    hints["semantic_ir"] = ctx.semantic_ir
    try:
        ctx.query_genes = _gene_extractor.extract(query)
    except Exception:
        log.warning("[ai_service] streaming gene extraction failed", exc_info=True)
    _record_timing(timings, "retrieval", semantic_start)

    _run_request_planning(ctx, hints, timings)

    if ctx.llm_plan:
        plan_summary = _plan_summary_from_plan(ctx.llm_plan)
        first_tool = ctx.llm_plan.subplans[0].tool
        yield {"type": "tool", "tool": first_tool, "summary": f"Plan: {plan_summary.get('task_type', 'query')} on {', '.join(plan_summary.get('tables', []))}"}

    if plan_only:
        yield {"type": "result", "data": _plan_only_response(ctx, query, timings)}
        return

    if not ctx.llm_plan:
        response = _validation_error_response(query, ctx, timings, "LLM plan generation failed")
        yield {"type": "error", "content": response.message}
        yield {"type": "result", "data": response}
        return

    if (getattr(ctx, "plan_generation_trace", {}) or {}).get("plan_type") == "multi":
        response = _execute_planned_multi_task(
            ctx=ctx,
            executor=executor,
            synthesizer=synthesizer,
            result_normalizer=result_normalizer,
            conversation_history=conversation_history,
            timings=timings,
        )
        if response:
            yield {"type": "content", "content": getattr(response, "markdown", None) or getattr(response, "content", "")}
            yield {"type": "result", "data": response}
            return
        err = _validation_error_response(query, ctx, timings, "Multi-plan generation produced no executable subplans.")
        yield {"type": "error", "content": err.message}
        yield {"type": "result", "data": err}
        return

    if not ctx.validated_plan:
        err = _validation_error_response(query, ctx, timings, "Planner produced no valid plan.")
        yield {"type": "error", "content": err.message}
        yield {"type": "result", "data": err}
        return

    # Stage 8: Execute validated tool
    yield {"type": "status", "status": "Executing tool", "detail": "Running the validated assistant tool."}
    db_start = time.perf_counter()
    try:
        ctx.sql_compile_status = {"status": "started", "tool": ctx.validated_plan.subplan.tool}
        tool_result = executor.execute(ctx.validated_plan)
        ctx.sql_compile_status = {"status": "executed", "tool": ctx.validated_plan.subplan.tool}
    except Exception as exc:
        ctx.sql_compile_status = {"status": "failed", "tool": ctx.validated_plan.subplan.tool, "error": str(exc)[:300]}
        err = _validation_error_response(query, ctx, timings, str(exc)[:300])
        yield {"type": "error", "content": err.message}
        yield {"type": "result", "data": err}
        return
    ctx.execution_result = tool_result
    _record_timing(timings, "db", db_start)

    row_count = getattr(tool_result, "row_count", 0) or 0
    yield {"type": "tool", "tool": ctx.validated_plan.subplan.tool, "summary": f"{row_count} rows returned"}

    # Empty result recovery
    empty_response = _empty_recovery.recover(ctx.validated_plan, ctx.execution_result)
    if empty_response:
        yield {"type": "status", "status": "No results found", "detail": "Returning an explicit empty result."}
        ctx.response = empty_response.model_copy(
            update={
                "metadata": {
                    **empty_response.metadata,
                    "timings": dict(timings or {}),
                    "plan_generation": dict(getattr(ctx, "plan_generation_trace", None) or {}),
                    "pipeline_trace": {
                        "last_stage": "empty_result_recovery",
                        "execution_status": "empty_result",
                        "plan_summary": _plan_summary_from_plan(ctx.validated_plan),
                    },
                }
            }
        )
        yield {"type": "content", "content": ctx.response.markdown}
        yield {"type": "result", "data": ctx.response}
        return

    # Stage 9: Synthesize response
    yield {"type": "status", "status": "Drafting final answer", "detail": "Synthesizing the query results into a readable answer."}
    synth_start = time.perf_counter()
    response = synthesizer.synthesize(ctx.validated_plan, tool_result, query, conversation_history=ctx.conversation_history)
    _record_timing(timings, "synthesis", synth_start)

    response = response.model_copy(
        update={
            "metadata": {
                **response.metadata,
                "timings": dict(timings or {}),
                "pipeline_trace": {
                    "last_stage": "synthesis",
                    "execution_status": "success",
                    "plan_summary": _plan_summary_from_plan(ctx.validated_plan),
                },
                "plan_generation": dict(getattr(ctx, "plan_generation_trace", None) or {}),
            }
        }
    )
    ctx.response = response
    yield {"type": "content", "content": getattr(response, "markdown", None) or getattr(response, "content", "")}
    yield {"type": "result", "data": response}




def _handle_pending_clarification_stream(
    query, pending, session_key, retriever, executor, synthesizer, result_normalizer, timings=None, request_id=None
):
    """Generator version of _handle_pending_clarification. Yields events for resolved clarification."""
    choice = match_clarification_choice(query, pending)
    if choice:
        choice_value = str(choice.get("value") or choice.get("label") or "").strip()
        _pending_store.resolve_with_choice(session_key, choice_value)
        if getattr(pending, "clarification_type", "slot") == "capability":
            yield from _execute_single_task_stream(
                pending.original_query, session_key, retriever,
                executor, synthesizer, result_normalizer,
                forced_capability=choice_value, timings=timings, request_id=request_id,
            )
        else:
            yield from _execute_single_task_stream(
                pending.original_query, session_key, retriever,
                executor, synthesizer, result_normalizer,
                selected_entity=choice, timings=timings, request_id=request_id,
            )
        return
    if is_continue_query(query):
        response = ClarificationResponse(
            contract_version="2.0",
            request_id=str(request_id or uuid4()),
            message=pending_message({"candidates": pending.candidates}),
            options=tuple(pending.options or ()),
            metadata={"reason": "pending_clarification_requested"},
        )
        yield {"type": "result", "data": response}
        return
    # None means continue normal flow - no yield


def _run_request_planning(
    ctx: PipelineContext,
    hints: dict,
    timings: dict | None,
) -> None:
    """Run LLM tool-plan pipeline. No legacy runtime fallback."""
    global _plan_generation_pipeline
    _plan_generation_pipeline = _plan_generation_pipeline or PlanGenerationPipeline()
    llm_start = time.perf_counter()
    result = _plan_generation_pipeline.run(ctx, hints)
    _record_timing(timings, "llm", llm_start)
    if result.success:
        return

    failure = result.failure_reason or "llm_tool_plan_failed"
    ctx.llm_plan_errors.append(f"llm_tool_plan_failed:{failure}")
    ctx.llm_plan = None
    ctx.validated_plan = None
    ctx.validation_errors = list(getattr(ctx, "validation_errors", None) or getattr(result, "contract_errors", None) or [])
    trace = dict(getattr(ctx, "plan_generation_trace", None) or {})
    trace.update(
        {
            "planner_source": getattr(result, "planner_source", trace.get("planner_source", "llm_tool_plan_v1")),
            "failure_reason": failure,
            "contract_errors": list(getattr(result, "contract_errors", None) or []),
            "regeneration_attempted": bool(trace.get("regeneration_attempted")),
            "guard_results": list(trace.get("guard_results") or []),
        }
    )
    ctx.plan_generation_trace = trace


def _execute_planned_multi_task(
    *,
    ctx: PipelineContext,
    executor,
    synthesizer,
    result_normalizer,
    conversation_history=None,
    timings=None,
) -> Any | None:
    """Execute validated multi-plan subplans produced by PlanGenerationPipeline."""
    trace = dict(getattr(ctx, "plan_generation_trace", None) or {})
    subplans = list(ctx.validated_plans)
    if not subplans:
        return None

    global _plan_graph_executor
    _plan_graph_executor = _plan_graph_executor or PlanGraphExecutor(executor, max_workers=get_plan_graph_max_workers())

    db_start = time.perf_counter()
    graph_results = _plan_graph_executor.execute(subplans)
    _record_timing(timings, "db", db_start)

    payloads = [item.to_normalizer_payload() for item in graph_results]
    normalized = result_normalizer.normalize_multi(payloads)

    synth_start = time.perf_counter()
    response = synthesizer.synthesize_multi(normalized, conversation_history=conversation_history)
    _record_timing(timings, "synthesis", synth_start)

    response = response.model_copy(
        update={
            "metadata": {
                **response.metadata,
            "multi_task": True,
            "subtask_count": normalized.get("subtask_count", len(subplans)),
            "success_count": normalized.get("success_count", 0),
            "failed_count": normalized.get("failed_count", 0),
            "row_count": normalized.get("row_count", 0),
                "timings": dict(timings or {}),
                "plan_generation": dict(getattr(ctx, "plan_generation_trace", None) or {}),
            }
        }
    )
    ctx.plan_generation_trace = {
        **trace,
        "executor_source": "plan_graph_executor",
        "graph_results": [
            {
                "subplan_id": item.subplan_id,
                "status": item.status,
                "error": item.error,
                "row_count": item.row_count,
                "sql_compile_status": item.sql_compile_status,
            }
            for item in graph_results
        ],
    }
    return response

