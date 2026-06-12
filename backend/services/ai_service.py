"""V16-only orchestrator for the RNAi database assistant."""

from __future__ import annotations

import logging
import time
from uuid import uuid4

from runtime_env import load_backend_env

from .assistant_help import call_answer_llm
from .assistant_runtime_guards import AssistantCapacityError
from .contracts import AnswerResponse, ClarificationResponse, ErrorResponse
from .v16 import EvidenceWorkflowV16, SESSION_STORE, V16Router, V16WorkflowError

load_backend_env()

log = logging.getLogger(__name__)
_v16_router = V16Router()


def get_ai_response_stream(messages, session_key="default", plan_only=False, request_id=None):
    """SSE streaming version. Delegates to the V16 pipeline."""
    yield from run_ai_pipeline(messages, session_key, plan_only, request_id=request_id)


def run_ai_pipeline(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    _v16_locked_state=None,
):
    """Unified assistant pipeline, now backed only by the V16 workflow."""
    request_id = str(request_id or uuid4())
    current_message = messages[-1] if messages else {}
    query = str(current_message.get("content", "")).strip()
    if not query:
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="EMPTY_QUESTION",
                message="I did not receive a question.",
                retryable=False,
            ),
        }
        return

    if plan_only:
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="PLAN_ONLY_UNSUPPORTED",
                message="Plan-only mode is not supported by the V16 assistant.",
                retryable=False,
                metadata={"pipeline": "evidence_v16"},
            ),
        }
        return

    if _v16_locked_state is None:
        with SESSION_STORE.request(session_key) as locked_state:
            yield from run_ai_pipeline(
                messages,
                session_key,
                plan_only,
                request_id=request_id,
                _v16_locked_state=locked_state,
            )
        return

    route_started = time.perf_counter()
    v16_decision = _v16_router.route(query)
    route_ms = round((time.perf_counter() - route_started) * 1000, 2)
    v16_workflow = None
    v16_route_resolution = None
    v16_mixed_answer_parts = ()

    if v16_decision.route == "clarification_candidate":
        yield {
            "type": "status",
            "status": "Resolving route",
            "detail": "Checking whether this needs an answer, evidence, mixed handling, or clarification.",
        }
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
            yield {
                "type": "result",
                "data": ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code=exc.failure.code,
                    message=exc.failure.message,
                    retryable=exc.failure.stage in {"capacity", "tool"},
                    metadata={
                        "pipeline": "v16_route_resolution",
                        "failure": exc.failure.model_dump(mode="json"),
                    },
                ),
            }
            return
        except Exception as exc:
            log.exception("[ai_service] v16 route resolution failed")
            yield {
                "type": "result",
                "data": ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code="V16_ROUTE_RESOLUTION_FAILED",
                    message="The v16 route resolver could not classify this request.",
                    retryable=True,
                    metadata={
                        "pipeline": "v16_route_resolution",
                        "reason": str(exc)[:300],
                    },
                ),
            }
            return

        if resolution.resolved_route == "clarify":
            yield {
                "type": "result",
                "data": ClarificationResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    message=resolution.clarification_question or "Please clarify your question.",
                    metadata={
                        "pipeline": "v16_route_resolution",
                        "route": v16_decision.model_dump(mode="json"),
                        "route_resolution": v16_route_resolution,
                    },
                ),
            }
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
        yield {
            "type": "status",
            "status": "Generating answer",
            "detail": "Using model knowledge without database tools.",
        }
        answer_query = " ".join(v16_decision.answer_parts)
        try:
            text = call_answer_llm(answer_query, {
                "pipeline": "v16_answer",
                "source_policy": "model_knowledge",
                "database_used": False,
            })
        except AssistantCapacityError as exc:
            yield {
                "type": "result",
                "data": ErrorResponse(
                    contract_version="2.0",
                    request_id=request_id,
                    code=exc.code,
                    message=exc.message,
                    retryable=exc.retryable,
                    metadata={"pipeline": "v16_answer", **dict(exc.metadata)},
                ),
            }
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

    if v16_decision.route != "evidence":
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="V16_ROUTE_UNSUPPORTED",
                message="The V16 router produced an unsupported route.",
                retryable=True,
                metadata={"pipeline": "evidence_v16", "route": v16_decision.model_dump(mode="json")},
            ),
        }
        return

    yield {
        "type": "status",
        "status": "Planning evidence retrieval",
        "detail": "Using the v16 evidence workflow.",
    }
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
            route_ms=route_ms,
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
                        "executed_tables": list(item.coverage.executed_tables),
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
    except V16WorkflowError as exc:
        log.exception("[ai_service] v16 evidence workflow failed")
        if exc.checkpoint_state is not None:
            SESSION_STORE.save(session_key, exc.checkpoint_state)
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code=exc.failure.code,
                message=exc.failure.message,
                retryable=exc.failure.stage in {"capacity", "tool"},
                metadata={"pipeline": "evidence_v16", "failure": exc.failure.model_dump(mode="json")},
            ),
        }
    except AssistantCapacityError as exc:
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code=exc.code,
                message=exc.message,
                retryable=exc.retryable,
                metadata={"pipeline": "evidence_v16", **dict(exc.metadata)},
            ),
        }
    except Exception as exc:
        log.exception("[ai_service] v16 evidence workflow failed")
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="V16_EVIDENCE_WORKFLOW_FAILED",
                message="The v16 evidence workflow could not complete this request.",
                retryable=True,
                metadata={"pipeline": "evidence_v16", "reason": str(exc)[:300]},
            ),
        }
