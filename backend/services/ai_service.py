"""V16-only orchestrator for the RNAi database assistant."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from uuid import uuid4

from runtime_env import load_backend_env

from .assistant_help import call_answer_llm, is_product_help_query
from .assistant_runtime_guards import AssistantCapacityError
from .contracts import AnswerDataResult, AnswerResponse, ErrorResponse
from .data_exposure_policy import assistant_anti_exfil_enabled, safe_error_message
from .ai_assistant import (
    CLAIM_DROP_LIMITATION,
    LANGUAGE_FALLBACK_LIMITATION,
    AssistantWorkflow,
    SESSION_STORE,
    AssistantWorkflowError,
)
from .ai_assistant.contracts import SessionState

load_backend_env()

log = logging.getLogger(__name__)

_DATABASE_OPERATION_RE = re.compile(
    r"\b(?:count|how many|list|show|find|retrieve|search|records?|entries|"
    r"compare|distribution|frequency|rank|top|most|least|which|database)\b|"
    r"(?:多少|列出|显示|查找|检索|记录|数据库|比较|分布|频次|排名|最高|最低)",
    re.IGNORECASE,
)
_CONCEPT_FRAME_RE = re.compile(
    r"^\s*(?:what is|what are|define|explain|why|how does|"
    r"什么是|解释|为什么|如何理解)\b",
    re.IGNORECASE,
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _question_language(text: str) -> str:
    return "zh" if _CJK_RE.search(str(text or "")) else "en"


def _log_delivery(result, request_id: str) -> None:
    """One line per request: what was found and what was delivered."""

    try:
        evidence = tuple(result.evidence)
        packet = getattr(result, "answer_packet", None)
        uses = tuple(getattr(packet, "uses", ())) if packet is not None else ()
        limitations = tuple(result.answer.limitations)
        payload = {
            "request_id": request_id,
            "terminal": result.terminal,
            "stop_reason": result.stop_reason,
            "rounds": len(result.rounds),
            "judge_accepted": len(result.judge.accepted_evidence_ids),
            "evidence_total": len(evidence),
            "gate_rejected": sum(1 for item in evidence if item.kind == "gate_rejected_evidence"),
            "tool_errors": sum(1 for item in evidence if item.kind == "tool_error_evidence"),
            "structural_fallback": sum(
                1 for use in uses if "structural_fallback" in (use.reason_codes or ())
            ),
            "composer_dropped": sum(1 for item in limitations if item == CLAIM_DROP_LIMITATION),
            "language_fallback": sum(1 for item in limitations if item == LANGUAGE_FALLBACK_LIMITATION),
            "elapsed_ms": result.timings.total_ms,
            "question_lang": _question_language(result.question),
        }
        log.info("assistant_delivery %s", json.dumps(payload, ensure_ascii=False, default=str))
    except Exception:  # logging must never break a request
        log.exception("[ai_service] delivery log failed")


def _log_failure(request_id: str, code: str, question: str) -> None:
    try:
        log.warning("assistant_delivery %s", json.dumps({
            "request_id": request_id,
            "terminal": "error",
            "error_code": code,
            "question_lang": _question_language(question),
        }, ensure_ascii=False))
    except Exception:
        log.exception("[ai_service] failure log failed")


def _requires_database_evidence(query: str) -> bool:
    """Classify capability from generic operators, never benchmark metadata."""

    if is_product_help_query(query):
        return False
    if _DATABASE_OPERATION_RE.search(query):
        return True
    return not bool(_CONCEPT_FRAME_RE.search(query))


def _new_assistant_workflow() -> AssistantWorkflow:
    return AssistantWorkflow()


def get_workbench_service():
    # Keep the optional workbench dependency off the ordinary chat import path.
    from .workbench.service import get_workbench_service as get_service

    return get_service()


def get_ai_response_stream(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    emit_status=None,
    cancel_event=None,
    analysis_context=None,
    sequence_context=None,
    capability_query=None,
):
    """SSE streaming version. Delegates to the V16 pipeline."""
    yield from run_ai_pipeline(
        messages,
        session_key,
        plan_only,
        request_id=request_id,
        emit_status=emit_status,
        cancel_event=cancel_event,
        **({"analysis_context": analysis_context} if analysis_context is not None else {}),
        **({"sequence_context": sequence_context} if sequence_context is not None else {}),
        **({"capability_query": capability_query} if capability_query is not None else {}),
    )


def run_ai_pipeline(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    _assistant_locked_state=None,
    emit_status=None,
    cancel_event=None,
    analysis_context=None,
    sequence_context=None,
    capability_query=None,
):
    """Unified assistant pipeline, now backed only by the V16 workflow."""
    request_id = str(request_id or uuid4())

    if analysis_context is not None:
        yield from _run_workbench_pipeline(
            analysis_context, request_id=request_id, plan_only=plan_only,
            emit_status=emit_status, cancel_event=cancel_event,
        )
        return

    def is_cancelled() -> bool:
        return bool(cancel_event and cancel_event.is_set())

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
                metadata={"pipeline": "evidence_assistant"},
            ),
        }
        return

    if _assistant_locked_state is None:
        with SESSION_STORE.request(session_key) as locked_state:
            yield from run_ai_pipeline(
                messages,
                session_key,
                plan_only,
                request_id=request_id,
                _assistant_locked_state=locked_state,
                emit_status=emit_status,
                cancel_event=cancel_event,
                **({"capability_query": capability_query} if capability_query is not None else {}),
                **({"sequence_context": sequence_context} if sequence_context is not None else {}),
            )
        return

    if is_cancelled():
        return

    requires_database = _requires_database_evidence(capability_query if capability_query is not None else query)
    if capability_query is not None:
        # Report/paper interpretation uses its owner-checked excerpt. Retrieve
        # fresh database evidence only when the actual question asks for it.
        requires_database = bool(
            re.search(r"数据库|公共图谱|\bdatabase\b|\bpublic graph\b", capability_query, re.I)
            and re.search(r"检索|查找|搜索|查询|统计|比较|筛选|哪些|多少|search|find|query|count|compare|how many|which", capability_query, re.I)
        )
    if sequence_context is None and not requires_database:
        yield {
            "type": "status",
            "status": "generating_answer",
            "detail": "Using the selected report without database tools." if capability_query is not None
                      else "Using model knowledge without database tools.",
        }
        try:
            if is_cancelled():
                return
            text = call_answer_llm(query, {
                "pipeline": "assistant_answer",
                "source_policy": "report_context" if capability_query is not None else "model_knowledge",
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
                    metadata={"pipeline": "assistant_answer", **dict(exc.metadata)},
                ),
            }
            return
        response = AnswerResponse(
            contract_version="2.0",
            request_id=request_id,
            content=text,
            markdown=text,
            metadata={
                "pipeline": "assistant_answer",
                "terminal": "answer",
                "source_policy": "report_context" if capability_query is not None else "model_knowledge",
            },
        )
        yield {"type": "content", "content": text}
        yield {"type": "result", "data": response}
        return

    yield {
        "type": "status",
        "status": "planning_evidence_retrieval",
        "detail": "Using the v16 evidence workflow.",
    }
    try:
        if is_cancelled():
            return
        result = _new_assistant_workflow().run(
            query,
            request_id=request_id,
            session_state=SessionState(session_id=session_key) if sequence_context is not None else _assistant_locked_state,
            emit_status=emit_status,
            cancel_event=cancel_event,
            **({"sequence_context": sequence_context} if sequence_context is not None else {}),
        )
        _log_delivery(result, request_id)
        if sequence_context is None:
            yield {
                "type": "status",
                "status": "saving_session",
                "detail": "Persisting assistant session state.",
            }
            SESSION_STORE.save(session_key, result.session_state)
        yield {
            "type": "status",
            "status": "assembling_response",
            "detail": "Preparing final response.",
        }
        for item in result.evidence:
            if item.origin != "executed" or item.kind not in {
                "content_evidence",
                "empty_evidence",
                "tool_error_evidence",
            }:
                continue
            yield {
                "type": "tool",
                "tool": item.tool,
                "subplan_id": item.tool_call_id,
                "summary": item.summary,
            }
        cited_ids = {eid for claim in result.answer.claims for eid in claim.evidence_ids}
        combined_answer = result.answer.answer
        response = AnswerResponse(
            contract_version="2.0",
            request_id=request_id,
            content=combined_answer,
            markdown=combined_answer,
            followup_questions=tuple(result.followup_questions),
            sources=tuple(
                {
                    "evidence_id": item.id,
                    "type": "database",
                    "executed_tables": list(item.coverage.executed_tables),
                }
                for item in result.evidence
                if item.id in cited_ids
            ),
            data_results=_answer_data_results(result),
            searchable_focus=_searchable_focus(result),
            metadata={
                "pipeline": "evidence_assistant",
                "terminal": result.terminal,
                "confidence": result.answer.confidence,
                "limitations": list(result.answer.limitations),
                "tables": _answer_tables(result),
            },
        )
        yield {"type": "content", "content": combined_answer}
        yield {"type": "result", "data": response}
    except AssistantWorkflowError as exc:
        log.exception("[ai_service] v16 evidence workflow failed")
        _log_failure(request_id, exc.failure.code, query)
        if exc.checkpoint_state is not None and sequence_context is None:
            SESSION_STORE.save(session_key, exc.checkpoint_state)
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code=exc.failure.code,
                message=exc.failure.message,
                retryable=exc.failure.stage in {"capacity", "tool"},
                metadata={"pipeline": "evidence_assistant", "failure": exc.failure.model_dump(mode="json")},
            ),
        }
    except AssistantCapacityError as exc:
        _log_failure(request_id, exc.code, query)
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code=exc.code,
                message=exc.message,
                retryable=exc.retryable,
                metadata={"pipeline": "evidence_assistant", **dict(exc.metadata)},
            ),
        }
    except Exception as exc:
        log.exception("[ai_service] v16 evidence workflow failed")
        _log_failure(request_id, "V16_EVIDENCE_WORKFLOW_FAILED", query)
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="V16_EVIDENCE_WORKFLOW_FAILED",
                message="The v16 evidence workflow could not complete this request.",
                retryable=True,
                metadata={"pipeline": "evidence_assistant", "reason": safe_error_message(exc, "Evidence workflow failed.")},
            ),
        }


def _run_workbench_pipeline(context, *, request_id, plan_only, emit_status, cancel_event):
    """Run one frozen report snapshot without touching the chat session store."""
    service = get_workbench_service()
    completed = False
    error = None

    def check_running():
        if datetime.now(timezone.utc) >= context.deadline_at:
            if cancel_event is not None:
                cancel_event.set()
            raise AssistantCapacityError("REPORT_DEADLINE_EXCEEDED", "Report deadline exceeded.")
        if cancel_event is not None and cancel_event.is_set():
            raise AssistantCapacityError("V16_CANCELLED", "Report generation was cancelled.")

    try:
        check_running()
        if plan_only:
            raise ValueError("Plan-only mode is not supported for reports.")
        question = context.snapshot.question
        if not question.strip():
            raise ValueError("The report snapshot has no question.")
        result = _new_assistant_workflow().run(
            question,
            request_id=context.report_id,
            session_state=SessionState(),
            emit_status=emit_status,
            cancel_event=cancel_event,
            analysis_context=context,
        )
        check_running()
        if result.terminal == "error":
            raise ValueError("The report workflow returned an error.")
        # Includes terminal=insufficient: the assembler owns its valid empty report.
        persisted = service.finish_workflow(context, result, cancel_event=cancel_event)
        response = _persisted_report_response(persisted, context, request_id, result.terminal)
        completed = True
        yield {"type": "result", "data": response}
    except Exception as exc:
        log.exception("[ai_service] workbench report failed")
        failure = getattr(exc, "failure", None)
        code = getattr(failure, "code", None) or getattr(exc, "code", None)
        error = {
            "code": str(code or "WORKBENCH_REPORT_FAILED"),
            "message": safe_error_message(exc, "Report generation or persistence failed."),
        }
        yield {
            "type": "result",
            "data": ErrorResponse(
                contract_version="2.0", request_id=request_id,
                code=error["code"], message=error["message"], retryable=False,
                metadata={"pipeline": "evidence_assistant", "report_id": context.report_id},
            ),
        }
    finally:
        if not completed:
            status = "failed"
            if datetime.now(timezone.utc) >= context.deadline_at:
                status = "interrupted"
            elif cancel_event is not None and cancel_event.is_set():
                status = "cancelled"
            try:
                service.end_run(context, status, error=error)
            except Exception:
                log.exception("[ai_service] could not persist report termination")


def _persisted_report_response(persisted, context, request_id, terminal):
    """Build the stream acknowledgement exclusively from the saved artifact."""
    if not isinstance(persisted, dict):
        raise ValueError("Report persistence did not return a report.")
    artifact = persisted
    report_id = persisted.get("report_id")
    workspace_id = persisted.get("workspace_id")
    schema_version = artifact.get("schema_version")
    if (
        report_id != context.report_id or workspace_id != context.workspace_id
        or schema_version != "rna-analysis-report/1"
        or persisted.get("status") not in {"supported", "partial", "insufficient_evidence"}
    ):
        raise ValueError("Report persistence did not return the completed requested artifact.")
    markdown = str(artifact.get("markdown") or "")
    return AnswerResponse(
        contract_version="2.0", request_id=request_id,
        content=markdown, markdown=markdown,
        metadata={
            "pipeline": "evidence_assistant", "terminal": terminal,
            "artifact_kind": "analysis_report", "workspace_id": workspace_id,
            "report_id": report_id, "report_schema_version": schema_version,
            "report_status": persisted["status"],
        },
    )


ROW_EVIDENCE_TOOLS = {"rows_by_entity", "rows_by_filters", "text_field_search"}


def _answer_data_results(result) -> tuple[AnswerDataResult, ...]:
    packet = getattr(result, "answer_packet", None)
    if packet is None:
        return ()
    evidence_by_id = {item.id: item for item in result.evidence}
    rows_by_evidence: dict[str, list[dict]] = {}
    for fact in packet.facts:
        if fact.kind != "row" or not isinstance(fact.value, dict):
            continue
        rows_by_evidence.setdefault(fact.evidence_id, []).append(fact.value)
    items: list[AnswerDataResult] = []
    for use in packet.uses:
        evidence = evidence_by_id.get(use.evidence_id)
        if (
            evidence is None
            or use.role != "answer"
            or use.disposition != "accepted"
            or evidence.tool not in ROW_EVIDENCE_TOOLS
        ):
            continue
        rows = tuple(rows_by_evidence.get(evidence.id, ()))
        if not rows:
            continue
        safe_rows = tuple(_safe_answer_row(row) for row in rows[:5]) if assistant_anti_exfil_enabled() else rows[:50]
        columns = _table_columns(safe_rows)
        items.append(AnswerDataResult(
            tool=evidence.tool,
            subplan_id=evidence.tool_call_id,
            columns=columns,
            rows=safe_rows,
            row_count=len(rows),
            warnings=(),
        ))
    return tuple(items)


SAFE_ASSISTANT_ROW_FIELDS = {
    "id", "target_pest", "pest_order", "target_gene", "gene_type", "phenotype",
    "rnai_efficiency_on_phenotype", "reference", "doi", "source_table", "matched_field",
}


def _safe_answer_row(row: dict) -> dict:
    safe = {}
    for key, value in row.items():
        if str(key) not in SAFE_ASSISTANT_ROW_FIELDS:
            continue
        text = str(value)
        safe[key] = text[:240] + "..." if len(text) > 240 else value
    return safe


def _answer_tables(result) -> list[str]:
    accepted = _accepted_answer_evidence_ids(result)
    tables: list[str] = []
    for evidence in result.evidence:
        if evidence.id not in accepted:
            continue
        for table in evidence.coverage.executed_tables:
            if table and table not in tables:
                tables.append(table)
    return tables


def _searchable_focus(result) -> tuple[dict, ...]:
    accepted = _accepted_answer_evidence_ids(result)
    row_keys = _row_keys_by_evidence(result)
    focus: list[dict] = []
    seen = set()
    for evidence in result.evidence:
        if evidence.id not in accepted:
            continue
        for scope in (evidence.source_params or {}).get("scope") or ():
            if not isinstance(scope, dict):
                continue
            value = scope.get("value")
            if value in (None, ""):
                continue
            concept = str(scope.get("field_concept") or "").strip()
            column = _column_for_concept(concept, row_keys.get(evidence.id, ()))
            key = (column, str(value))
            if not column or key in seen:
                continue
            seen.add(key)
            focus.append({
                "label": f"{column} - {value}",
                "value": str(value),
                "column": column,
                "operator": scope.get("operator") or "=",
                "source": "assistant_answer_evidence_scope",
            })
    return tuple(focus)


def _accepted_answer_evidence_ids(result) -> set[str]:
    packet = getattr(result, "answer_packet", None)
    if packet is not None:
        return {
            use.evidence_id
            for use in packet.uses
            if use.role in {"answer", "enrichment"}
            and use.disposition == "accepted"
        }
    return set(result.judge.accepted_evidence_ids)


def _row_keys_by_evidence(result) -> dict[str, tuple[str, ...]]:
    keys: dict[str, tuple[str, ...]] = {}
    packet = getattr(result, "answer_packet", None)
    if packet is None:
        return keys
    rows_by_evidence: dict[str, list[dict]] = {}
    for fact in packet.facts:
        if fact.kind == "row" and isinstance(fact.value, dict):
            rows_by_evidence.setdefault(fact.evidence_id, []).append(fact.value)
    for evidence_id, rows in rows_by_evidence.items():
        keys[evidence_id] = _table_columns(tuple(rows))
    return keys


def _table_columns(rows: tuple[dict, ...]) -> tuple[str, ...]:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(str(key))
    return tuple(columns)


def _column_for_concept(concept: str, columns: tuple[str, ...]) -> str:
    wanted = _normalize_column_name(concept)
    for column in columns:
        if _normalize_column_name(column) == wanted:
            return column
    return ""


def _normalize_column_name(value: str) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum())
