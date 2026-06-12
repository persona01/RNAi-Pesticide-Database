"""Independent LLM-led evidence workflow for AI assistant v15."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from typing import Any, Callable
from uuid import uuid4

from config import (
    ASSISTANT_V15_MAX_ROUNDS,
    ASSISTANT_V15_MAX_TOOLS_PER_ROUND,
    ASSISTANT_V15_MAX_TOTAL_TOOLS,
    ASSISTANT_V15_TOOL_TIMEOUT_SECONDS,
    DEEPSEEK_API_BASE,
    DEEPSEEK_API_KEY,
    DEEPSEEK_MODEL,
)
from database import get_timed_db, rows_to_dicts

from .ai_indexes.shared import (
    get_shared_entity_index,
    get_shared_gene_index,
    get_shared_schema_index,
)
from .assistant_help import load_help_reference
from .assistant_runtime_guards import db_gate, llm_gate, tool_gate
from .contracts import ValidatedPlan
from .contracts.evidence_v15 import (
    ComposerOutput,
    EvidenceItem,
    EvidenceLineage,
    EvidenceSource,
    GroundingBinding,
    JudgeOutput,
    NormalizationChange,
    PlannerGrounderOutput,
    SchemaGrounding,
    ToolRequest,
    WorkflowResult,
)
from .contracts.plan import (
    AggregateSubplan,
    AggregationSpec,
    CompareSubplan,
    DataAggregateInput,
    DataCompareInput,
    DataQueryInput,
    FilterSpec,
    OrderSpec,
    QuerySubplan,
)
from .deepseek_http_client import post_chat_completions
from .tool_executor import ToolExecutor

log = logging.getLogger(__name__)

READ_ONLY_TOOLS = frozenset(
    {
        "docs_search",
        "schema_snippet",
        "entity_search",
        "gene_search",
        "table_stats",
        "sample_rows",
        "structured_query_readonly",
        "structured_aggregate_readonly",
        "structured_compare_readonly",
    }
)
STRUCTURED_TOOLS = frozenset(
    {"sample_rows", "structured_query_readonly", "structured_aggregate_readonly", "structured_compare_readonly"}
)
ALLOWED_OPERATORS = frozenset({"=", "!=", "<>", ">", ">=", "<", "<=", "IN", "BETWEEN", "LIKE", "ILIKE", "IS", "IS NOT"})
OPERATOR_ALIASES = {"EQ": "=", "EQUALS": "=", "NE": "!=", "GTE": ">=", "LTE": "<=", "NOT EQUALS": "!="}
DEFAULT_TABLES = ("sigs", "higs", "migs", "vigs", "others")


@dataclass(frozen=True)
class WorkflowBudget:
    max_rounds: int = 2
    max_tools_per_round: int = 4
    max_total_tools: int = 8
    per_tool_timeout: float = 15.0
    min_grounding_confidence: float = 0.55


class EvidenceWorkflowError(RuntimeError):
    pass


class JsonLlmClient:
    def __init__(self, timeout_seconds: int | None = None):
        self.timeout_seconds = int(timeout_seconds or os.getenv("ASSISTANT_V15_LLM_TIMEOUT_SECONDS", "90"))

    def __call__(self, purpose: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        if not DEEPSEEK_API_KEY:
            raise EvidenceWorkflowError("AI API key is not configured")
        gate_purpose = "planner" if purpose == "planner" else "synthesis"
        with llm_gate(gate_purpose):
            response = post_chat_completions(
                DEEPSEEK_API_BASE,
                DEEPSEEK_API_KEY,
                {
                    "model": DEEPSEEK_MODEL,
                    "messages": messages,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                },
                timeout=self.timeout_seconds,
            )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)


class ToolGate:
    def check(
        self,
        request: ToolRequest,
        *,
        round_number: int,
        round_calls: int,
        total_calls: int,
        seen_fingerprints: set[str],
        budget: WorkflowBudget,
    ) -> tuple[bool, str, str]:
        if request.tool not in READ_ONLY_TOOLS:
            return False, "tool_not_allowed", ""
        if round_calls >= budget.max_tools_per_round or total_calls >= budget.max_total_tools:
            return False, "tool_budget_exhausted", ""
        fingerprint = _request_fingerprint(request)
        if fingerprint in seen_fingerprints:
            return False, "duplicate_call", fingerprint
        if round_number > budget.max_rounds:
            return False, "max_rounds", fingerprint
        return True, "", fingerprint


class SchemaNormalizer:
    def __init__(self, schema_index=None):
        self.schema_index = schema_index or get_shared_schema_index()

    def normalize(
        self, request: ToolRequest, grounding: SchemaGrounding | None
    ) -> tuple[ToolRequest, SchemaGrounding | None, tuple[NormalizationChange, ...]]:
        changes: list[NormalizationChange] = []
        params = _trim_value(request.params)
        normalized_request = request.model_copy(update={"params": params})
        if grounding is None:
            return normalized_request, None, ()

        table_lookup = {table.lower(): table for table in self.schema_index.all_tables()}
        tables = []
        for raw_table in grounding.tables:
            clean = str(raw_table).strip()
            normalized = table_lookup.get(clean.lower(), clean)
            tables.append(normalized)
            if normalized != raw_table:
                changes.append(_change("table", raw_table, normalized, "table_casing"))

        bindings = []
        for binding in grounding.bindings:
            table = tables[0] if len(tables) == 1 else None
            column = self.schema_index.resolve_column(str(binding.column).strip(), table=table) or str(binding.column).strip()
            operator_raw = str(binding.operator or "=").strip()
            operator = OPERATOR_ALIASES.get(operator_raw.upper(), operator_raw.upper())
            value = _trim_value(binding.value)
            if column != binding.column:
                changes.append(_change("column", binding.column, column, "column_alias"))
            if operator != binding.operator:
                changes.append(_change("operator", binding.operator, operator, "operator_alias"))
            if value != binding.value:
                changes.append(_change("value", binding.value, value, "trim"))
            bindings.append(binding.model_copy(update={"column": column, "operator": operator, "value": value}))

        normalized_grounding = grounding.model_copy(update={"tables": tuple(tables), "bindings": tuple(bindings)})
        return normalized_request, normalized_grounding, tuple(changes)


class SchemaGate:
    def __init__(self, schema_index=None):
        self.schema_index = schema_index or get_shared_schema_index()

    def check(
        self,
        request: ToolRequest,
        grounding: SchemaGrounding | None,
        *,
        min_confidence: float,
    ) -> tuple[bool, str]:
        if grounding is None:
            if request.tool in STRUCTURED_TOOLS | {"table_stats"}:
                return False, "Missing schema grounding"
            return True, ""
        if grounding.tool_request_id != request.id:
            return False, "Grounding tool_request_id does not match request"
        known_tables = set(self.schema_index.all_tables())
        for table in grounding.tables:
            if table not in known_tables:
                return False, f"Table '{table}' not found"
        for binding in grounding.bindings:
            if binding.confidence < min_confidence:
                return False, f"Binding confidence below threshold for '{binding.column}'"
            if binding.operator not in ALLOWED_OPERATORS:
                return False, f"Operator '{binding.operator}' is not allowed"
            for table in grounding.tables:
                if binding.column not in self.schema_index.columns_for_table(table):
                    return False, f"Column '{binding.column}' not found in table '{table}'"
        if request.tool in STRUCTURED_TOOLS and not grounding.tables:
            return False, "Structured query requires at least one table"
        return True, ""


class EvidenceToolExecutor:
    def __init__(self, schema_index=None, entity_index=None, gene_index=None, tool_executor=None):
        self.schema_index = schema_index or get_shared_schema_index()
        self.entity_index = entity_index or get_shared_entity_index()
        self.gene_index = gene_index or get_shared_gene_index()
        self.tool_executor = tool_executor or ToolExecutor(schema_index=self.schema_index)

    def execute(
        self,
        request: ToolRequest,
        grounding: SchemaGrounding | None,
        *,
        request_id: str,
        round_number: int,
        evidence_id: str,
        changes: tuple[NormalizationChange, ...],
        timeout_seconds: float = 15.0,
    ) -> EvidenceItem:
        started = time.perf_counter()
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="evidence-v15-tool")
        try:
            with tool_gate():
                future = pool.submit(self._execute_payload, request, grounding, request_id=request_id)
                try:
                    payload, source = future.result(timeout=max(0.1, float(timeout_seconds)))
                except FutureTimeoutError as exc:
                    future.cancel()
                    raise EvidenceWorkflowError(
                        f"{request.tool} exceeded the {timeout_seconds:g}s tool timeout"
                    ) from exc
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            payload = {**payload, "elapsed_ms": elapsed_ms}
            rows = list(payload.get("rows") or [])
            candidates = list(payload.get("candidates") or [])
            item_count = len(rows) if "rows" in payload else len(candidates)
            if item_count == 0 and request.tool not in {"docs_search", "schema_snippet", "table_stats"}:
                return _evidence(
                    evidence_id, round_number, request, grounding, changes,
                    kind="empty_evidence", status="empty",
                    summary=f"{request.tool} returned no matching evidence.",
                    source=source, payload=payload,
                )
            claims = _conservative_claims(request.tool, payload, source)
            return _evidence(
                evidence_id, round_number, request, grounding, changes,
                kind="content_evidence", status="ok",
                summary=_evidence_summary(request.tool, payload),
                claims=claims, source=source, payload=payload,
            )
        except Exception as exc:
            log.exception("v15 tool failed: %s", request.tool)
            return _evidence(
                evidence_id, round_number, request, grounding, changes,
                kind="tool_error_evidence", status="tool_failed",
                summary=f"{request.tool} failed: {str(exc)[:240]}",
                source=EvidenceSource(type="database", tables=tuple(grounding.tables if grounding else ())),
                payload={"error_type": type(exc).__name__},
            )
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def _execute_payload(
        self, request: ToolRequest, grounding: SchemaGrounding | None, *, request_id: str
    ) -> tuple[dict[str, Any], EvidenceSource]:
        query = str(request.params.get("query") or request.intent)
        if request.tool == "docs_search":
            text = load_help_reference()
            terms = [term for term in re.split(r"\W+", query.lower()) if len(term) > 2]
            chunks = [chunk.strip() for chunk in text.split("\n\n") if chunk.strip()]
            matched = [chunk for chunk in chunks if any(term in chunk.lower() for term in terms)][:8]
            return {"documents": matched, "query": query}, EvidenceSource(type="documentation")
        if request.tool == "schema_snippet":
            tables = tuple(grounding.tables if grounding and grounding.tables else DEFAULT_TABLES)
            rows = [{"table": table, "columns": self.schema_index.columns_for_table(table)} for table in tables]
            return {"rows": rows}, EvidenceSource(type="schema", tables=tables)
        if request.tool == "entity_search":
            candidates = self.entity_index.search(query, top_k=int(request.params.get("limit", 8)))
            return {"candidates": candidates}, EvidenceSource(type="index")
        if request.tool == "gene_search":
            candidates = self.gene_index.search(query, top_k=int(request.params.get("limit", 8)))
            return {"candidates": candidates}, EvidenceSource(type="index")
        if request.tool == "table_stats":
            tables = tuple(grounding.tables if grounding and grounding.tables else DEFAULT_TABLES)
            rows = self._table_stats(tables)
            return {"rows": rows}, EvidenceSource(type="database", tables=tables, columns=("record_count",))

        plan = self._validated_plan(request, grounding, request_id)
        with db_gate():
            result = self.tool_executor.execute(plan)
        if result.status == "failure":
            raise EvidenceWorkflowError(result.message)
        payload = {
            "columns": list(result.columns),
            "rows": list(result.rows),
            "row_count": result.row_count,
            "warnings": list(result.warnings),
        }
        tables = tuple(grounding.tables if grounding else ())
        return payload, EvidenceSource(type="database", tables=tables, columns=tuple(result.columns))

    @staticmethod
    def _table_stats(tables: tuple[str, ...]) -> list[dict[str, Any]]:
        conn, _ = get_timed_db()
        try:
            rows = []
            for table in tables:
                cursor = conn.execute(f'SELECT COUNT(*) AS "record_count" FROM {table}')
                values = rows_to_dicts(cursor.fetchall())
                rows.append({"table": table, "record_count": values[0]["record_count"] if values else 0})
            return rows
        finally:
            conn.close()

    def _validated_plan(
        self, request: ToolRequest, grounding: SchemaGrounding | None, request_id: str
    ) -> ValidatedPlan:
        if grounding is None:
            raise EvidenceWorkflowError("Structured tool requires schema grounding")
        params = dict(request.params)
        filters = [
            FilterSpec(column=item.column, operator=item.operator, value=item.value)
            for item in grounding.bindings
            if item.role == "filter_constraint"
        ]
        select = tuple(params.get("select") or _default_select(self.schema_index, grounding.tables))
        group_by = tuple(params.get("group_by") or [item.column for item in grounding.bindings if item.role == "group_by"])
        aggregations = tuple(AggregationSpec.model_validate(item) for item in params.get("aggregations") or ())
        order_by = tuple(OrderSpec.model_validate(item) for item in params.get("order_by") or ())
        limit = min(max(int(params.get("limit", 20)), 1), 200)
        common = {
            "task_type": request.tool,
            "tables": grounding.tables,
            "filters": tuple(filters),
            "select": select,
            "group_by": group_by,
            "aggregations": aggregations,
            "order_by": order_by,
            "limit": limit,
            "distinct": bool(params.get("distinct", False)),
        }
        dependency = "independent"
        if request.tool == "structured_aggregate_readonly":
            input_obj = DataAggregateInput(**common)
            subplan = AggregateSubplan(
                subplan_id=request.id, question=request.intent, dependency=dependency, depends_on=(),
                tool="data.aggregate_records", intent=str(params.get("intent") or "count"), input=input_obj,
            )
        elif request.tool == "structured_compare_readonly":
            input_obj = DataCompareInput(**common, compare_contract=dict(params.get("compare_contract") or {}))
            subplan = CompareSubplan(
                subplan_id=request.id, question=request.intent, dependency=dependency, depends_on=(),
                tool="data.compare_records", intent="compare", input=input_obj,
            )
        else:
            input_obj = DataQueryInput(**common)
            subplan = QuerySubplan(
                subplan_id=request.id, question=request.intent, dependency=dependency, depends_on=(),
                tool="data.query_records", intent="lookup", input=input_obj,
            )
        return ValidatedPlan.from_subplan(
            request_id=request_id,
            subplan=subplan,
            trusted_slot_coverage=1.0,
            trusted_filters=[item.model_dump(mode="json") for item in filters],
        )


class EvidenceWorkflow:
    def __init__(
        self,
        *,
        llm_call: Callable[[str, list[dict[str, str]]], dict[str, Any]] | None = None,
        budget: WorkflowBudget | None = None,
        schema_index=None,
        tool_executor: EvidenceToolExecutor | None = None,
    ):
        self.llm_call = llm_call or JsonLlmClient()
        self.budget = budget or WorkflowBudget(
            max_rounds=ASSISTANT_V15_MAX_ROUNDS,
            max_tools_per_round=ASSISTANT_V15_MAX_TOOLS_PER_ROUND,
            max_total_tools=ASSISTANT_V15_MAX_TOTAL_TOOLS,
            per_tool_timeout=ASSISTANT_V15_TOOL_TIMEOUT_SECONDS,
        )
        self.schema_index = schema_index or get_shared_schema_index()
        self.tool_gate = ToolGate()
        self.normalizer = SchemaNormalizer(self.schema_index)
        self.schema_gate = SchemaGate(self.schema_index)
        self.executor = tool_executor or EvidenceToolExecutor(schema_index=self.schema_index)

    def run(self, question: str, *, request_id: str | None = None) -> WorkflowResult:
        request_id = str(request_id or uuid4())
        evidence: list[EvidenceItem] = []
        seen_fingerprints: set[str] = set()
        failure_counts: dict[str, int] = {}
        previous_attempts: list[dict[str, Any]] = []
        last_judge = JudgeOutput(enough=False, missing_aspects=("No evidence has been evaluated.",))
        total_calls = 0
        stop_reason = ""

        for round_number in range(1, self.budget.max_rounds + 1):
            planner = self._plan(
                question, round_number, evidence, last_judge, previous_attempts,
                budget_left=self.budget.max_total_tools - total_calls,
            )
            grounding_by_request = {item.tool_request_id: item for item in planner.schema_grounding}
            round_calls = 0
            round_new = 0
            for request in planner.plan.tool_requests:
                allowed, reason, fingerprint = self.tool_gate.check(
                    request,
                    round_number=round_number,
                    round_calls=round_calls,
                    total_calls=total_calls,
                    seen_fingerprints=seen_fingerprints,
                    budget=self.budget,
                )
                if not allowed:
                    previous_attempts.append({"tool_request_id": request.id, "status": reason})
                    if reason == "tool_budget_exhausted":
                        stop_reason = reason
                        break
                    continue
                seen_fingerprints.add(fingerprint)
                round_calls += 1
                total_calls += 1
                normalized_request, normalized_grounding, changes = self.normalizer.normalize(
                    request, grounding_by_request.get(request.id)
                )
                schema_ok, schema_reason = self.schema_gate.check(
                    normalized_request,
                    normalized_grounding,
                    min_confidence=self.budget.min_grounding_confidence,
                )
                evidence_id = f"e{len(evidence) + 1}"
                if not schema_ok:
                    item = _evidence(
                        evidence_id, round_number, normalized_request, normalized_grounding, changes,
                        kind="schema_error_evidence", status="schema_unresolved",
                        summary=schema_reason,
                        source=EvidenceSource(
                            type="schema",
                            tables=tuple(normalized_grounding.tables if normalized_grounding else ()),
                        ),
                    )
                else:
                    item = self.executor.execute(
                        normalized_request,
                        normalized_grounding,
                        request_id=request_id,
                        round_number=round_number,
                        evidence_id=evidence_id,
                        changes=changes,
                        timeout_seconds=self.budget.per_tool_timeout,
                    )
                evidence.append(item)
                round_new += 1
                signature = f"{item.kind}:{item.status}:{item.summary}"
                if item.kind in {"schema_error_evidence", "tool_error_evidence"}:
                    failure_counts[signature] = failure_counts.get(signature, 0) + 1
                    if failure_counts[signature] >= 3:
                        stop_reason = "repeated_planner_failure"
                        break
                previous_attempts.append(
                    {"tool_request_id": request.id, "tool": request.tool, "evidence_id": item.id, "status": item.status}
                )
            last_judge = self._judge(question, evidence)
            self._validate_judge(last_judge, evidence)
            if last_judge.enough:
                stop_reason = last_judge.stop_reason or "judge_enough"
                break
            if stop_reason:
                break
            if round_new == 0:
                stop_reason = "no_new_evidence"
                break
            if round_number == self.budget.max_rounds:
                stop_reason = last_judge.stop_reason or "max_rounds"

        accepted = [
            item for item in evidence
            if item.kind == "content_evidence" and item.id in set(last_judge.accepted_evidence_ids)
        ]
        if not accepted and not stop_reason:
            stop_reason = "insufficient_accepted_evidence"
        composer = self._compose(question, accepted, last_judge, stop_reason)
        self._validate_composer(composer, accepted, last_judge)
        terminal = "answer"
        if composer.needs_clarification:
            terminal = "clarification"
        elif not last_judge.enough or not accepted:
            terminal = "insufficient"
        return WorkflowResult(
            request_id=request_id,
            question=question,
            terminal=terminal,
            answer=composer,
            evidence=tuple(evidence),
            judge=last_judge,
            rounds=max((item.round for item in evidence), default=1),
            tool_calls=total_calls,
            stop_reason=stop_reason,
            trace={
                "accepted_evidence_ids": list(last_judge.accepted_evidence_ids),
                "rejected_evidence": [item.model_dump(mode="json") for item in last_judge.rejected_evidence],
                "previous_attempts": previous_attempts,
            },
        )

    def _plan(self, question, round_number, evidence, judge, previous_attempts, budget_left):
        context = {
            "question": question,
            "round": round_number,
            "accepted_evidence": [
                _evidence_for_llm(item) for item in evidence
                if item.id in set(judge.accepted_evidence_ids) and item.kind == "content_evidence"
            ],
            "rejected_evidence": [item.model_dump(mode="json") for item in judge.rejected_evidence],
            "error_evidence": [
                {"id": item.id, "kind": item.kind, "summary": item.summary}
                for item in evidence if item.kind in {"schema_error_evidence", "tool_error_evidence"}
            ],
            "missing_aspects": list(judge.missing_aspects),
            "previous_attempts": previous_attempts,
            "budget_left": budget_left,
            "available_tables": self.schema_index.all_tables(),
            "schema": {table: self.schema_index.columns_for_table(table) for table in self.schema_index.all_tables()},
        }
        raw = self.llm_call("planner", _planner_messages(context))
        return PlannerGrounderOutput.model_validate(raw)

    def _judge(self, question: str, evidence: list[EvidenceItem]) -> JudgeOutput:
        raw = self.llm_call(
            "judge",
            _judge_messages(
                {
                    "question": question,
                    "evidence": [_evidence_for_llm(item) for item in evidence],
                }
            ),
        )
        return JudgeOutput.model_validate(raw)

    def _compose(
        self,
        question: str,
        accepted: list[EvidenceItem],
        judge: JudgeOutput,
        stop_reason: str,
    ) -> ComposerOutput:
        raw = self.llm_call(
            "composer",
            _composer_messages(
                {
                    "question": question,
                    "accepted_content_evidence": [_evidence_for_llm(item) for item in accepted],
                    "enough": judge.enough,
                    "missing_aspects": list(judge.missing_aspects),
                    "stop_reason": stop_reason or judge.stop_reason,
                }
            ),
        )
        return ComposerOutput.model_validate(raw)

    @staticmethod
    def _validate_judge(judge: JudgeOutput, evidence: list[EvidenceItem]) -> None:
        by_id = {item.id: item for item in evidence}
        unknown = [item for item in judge.accepted_evidence_ids if item not in by_id]
        if unknown:
            raise EvidenceWorkflowError(f"Judge accepted unknown evidence ids: {unknown}")
        invalid = [
            item for item in judge.accepted_evidence_ids
            if by_id[item].kind in {"schema_error_evidence", "tool_error_evidence"}
        ]
        if invalid:
            raise EvidenceWorkflowError(f"Judge accepted error evidence: {invalid}")

    @staticmethod
    def _validate_composer(
        composer: ComposerOutput, accepted: list[EvidenceItem], judge: JudgeOutput
    ) -> None:
        if not composer.answer.strip():
            raise EvidenceWorkflowError("Composer returned an empty answer")
        accepted_ids = {item.id for item in accepted}
        if not set(composer.used_evidence_ids).issubset(accepted_ids):
            raise EvidenceWorkflowError("Composer cited evidence outside the accepted content set")
        if not judge.enough and not composer.limitations:
            raise EvidenceWorkflowError("Composer must state limitations when evidence is insufficient")


def _request_fingerprint(request: ToolRequest) -> str:
    return json.dumps(
        {"tool": request.tool, "intent": request.intent, "params": request.params},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


def _change(field: str, before: Any, after: Any, change_type: str) -> NormalizationChange:
    return NormalizationChange.model_validate(
        {"field": field, "from": before, "to": after, "type": change_type}
    )


def _trim_value(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return [_trim_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_trim_value(item) for item in value)
    if isinstance(value, dict):
        return {str(key).strip(): _trim_value(item) for key, item in value.items()}
    return value


def _default_select(schema_index, tables: tuple[str, ...]) -> tuple[str, ...]:
    preferred = ("ID", "Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Phenotype", "Reference")
    if not tables:
        return ("ID",)
    common = set(schema_index.columns_for_table(tables[0]))
    for table in tables[1:]:
        common &= set(schema_index.columns_for_table(table))
    selected = tuple(column for column in preferred if column in common)
    return selected or tuple(sorted(common)[:8])


def _evidence(
    evidence_id: str,
    round_number: int,
    request: ToolRequest,
    grounding: SchemaGrounding | None,
    changes: tuple[NormalizationChange, ...],
    *,
    kind: str,
    status: str,
    summary: str,
    source: EvidenceSource,
    payload: dict[str, Any] | None = None,
    claims: tuple[str, ...] = (),
) -> EvidenceItem:
    return EvidenceItem(
        id=evidence_id,
        round=round_number,
        tool_request_id=request.id,
        tool=request.tool,
        kind=kind,
        status=status,
        summary=summary,
        claims=claims,
        source=source,
        payload=dict(payload or {}),
        lineage=EvidenceLineage(
            tool_request_id=request.id,
            grounding_id=grounding.id if grounding else None,
            normalization_changes=changes,
        ),
    )


def _evidence_summary(tool: str, payload: dict[str, Any]) -> str:
    if "row_count" in payload:
        return f"{tool} returned {payload['row_count']} database rows."
    if "rows" in payload:
        return f"{tool} returned {len(payload['rows'])} rows."
    if "candidates" in payload:
        return f"{tool} returned {len(payload['candidates'])} candidates."
    if "documents" in payload:
        return f"{tool} returned {len(payload['documents'])} documentation excerpts."
    return f"{tool} returned evidence."


def _conservative_claims(
    tool: str, payload: dict[str, Any], source: EvidenceSource
) -> tuple[str, ...]:
    claims = [_evidence_summary(tool, payload)]
    rows = list(payload.get("rows") or [])
    for row in rows[:5]:
        claims.append(f"Observed row: {json.dumps(row, ensure_ascii=False, sort_keys=True, default=str)}")
    candidates = list(payload.get("candidates") or [])
    for candidate in candidates[:5]:
        claims.append(f"Observed candidate: {json.dumps(candidate, ensure_ascii=False, sort_keys=True, default=str)}")
    if source.tables:
        claims.append(f"Evidence source tables: {', '.join(source.tables)}.")
    return tuple(claims)


def _evidence_for_llm(item: EvidenceItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "tool_request_id": item.tool_request_id,
        "kind": item.kind,
        "status": item.status,
        "summary": item.summary,
        "claims": list(item.claims),
        "source": item.source.model_dump(mode="json"),
        "payload": item.payload,
    }


def _planner_messages(context: dict[str, Any]) -> list[dict[str, str]]:
    system = """You are PlannerGrounder for an RNAi evidence retrieval workflow.
Return JSON only. Plan up to four read-only tools and ground every structured/database tool.
Use exact table and column names from schema. Do not write SQL.
Output: {"plan":{"tool_requests":[{"id":"t1","tool":"...","intent":"...","params":{}}]},"schema_grounding":[{"id":"g1","tool_request_id":"t1","tables":[],"bindings":[],"uncertainties":[]}]}.
Structured params may include select, group_by, aggregations, order_by, limit, distinct, compare_contract.
Allowed tools: docs_search, schema_snippet, entity_search, gene_search, table_stats, sample_rows, structured_query_readonly, structured_aggregate_readonly, structured_compare_readonly."""
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]


def _judge_messages(context: dict[str, Any]) -> list[dict[str, str]]:
    system = """You are RetrievalJudge. Evaluate only whether supplied evidence answers the question.
Return JSON only with enough, accepted_evidence_ids, rejected_evidence, missing_aspects, stop_reason.
Never output tools, tables, filters, parameters, or a next plan. Never accept schema_error_evidence or tool_error_evidence."""
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]


def _composer_messages(context: dict[str, Any]) -> list[dict[str, str]]:
    system = """You are the final answer Composer. Use only accepted_content_evidence.
Return JSON only with answer, used_evidence_ids, limitations, confidence, needs_clarification, clarification_question.
Do not invent entities, counts, citations, or facts. If enough is false, state concrete limitations."""
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(context, ensure_ascii=False)}]
