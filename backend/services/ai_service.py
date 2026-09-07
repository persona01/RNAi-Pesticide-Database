"""V16-only orchestrator for the RNAi database assistant."""

from __future__ import annotations

import logging
import re
from uuid import uuid4

from runtime_env import load_backend_env

from .assistant_help import call_answer_llm, is_product_help_query
from .assistant_runtime_guards import AssistantCapacityError
from .contracts import AnswerDataResult, AnswerResponse, ErrorResponse
from .data_exposure_policy import assistant_anti_exfil_enabled, safe_error_message
from .v16 import EvidenceWorkflowV16, SESSION_STORE, V16WorkflowError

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


def _requires_database_evidence(query: str) -> bool:
    """Classify capability from generic operators, never benchmark metadata."""

    if is_product_help_query(query):
        return False
    if _DATABASE_OPERATION_RE.search(query):
        return True
    return not bool(_CONCEPT_FRAME_RE.search(query))


def _new_v16_workflow() -> EvidenceWorkflowV16:
    return EvidenceWorkflowV16()


def get_ai_response_stream(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    emit_status=None,
    cancel_event=None,
):
    """SSE streaming version. Delegates to the V16 pipeline."""
    yield from run_ai_pipeline(
        messages,
        session_key,
        plan_only,
        request_id=request_id,
        emit_status=emit_status,
        cancel_event=cancel_event,
    )


def run_ai_pipeline(
    messages,
    session_key="default",
    plan_only=False,
    request_id=None,
    _v16_locked_state=None,
    emit_status=None,
    cancel_event=None,
):
    """Unified assistant pipeline, now backed only by the V16 workflow."""
    request_id = str(request_id or uuid4())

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
                emit_status=emit_status,
                cancel_event=cancel_event,
            )
        return

    if is_cancelled():
        return

    if not _requires_database_evidence(query):
        yield {
            "type": "status",
            "status": "generating_answer",
            "detail": "Using model knowledge without database tools.",
        }
        try:
            if is_cancelled():
                return
            text = call_answer_llm(query, {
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
        result = _new_v16_workflow().run(
            query,
            request_id=request_id,
            session_state=_v16_locked_state,
            emit_status=emit_status,
            cancel_event=cancel_event,
        )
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
                "pipeline": "evidence_v16",
                "terminal": result.terminal,
                "confidence": result.answer.confidence,
                "limitations": list(result.answer.limitations),
                "tables": _answer_tables(result),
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
                metadata={"pipeline": "evidence_v16", "reason": safe_error_message(exc, "Evidence workflow failed.")},
            ),
        }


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
                "source": "v16_answer_evidence_scope",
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
