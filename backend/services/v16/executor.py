from __future__ import annotations

import time
from typing import Callable

from database import get_timed_db, rows_to_dicts

from .catalog import V16EvidenceCatalog
from .contracts import EvidenceCoverage, EvidenceItem, EvidenceLineage, ToolCall
from .gate import requested_concepts
from .resource_budget import RESOURCE_BUDGET
from .value_tools import ValueTools
from .db_tools import DatabaseTools


VALUE_TOOLS = frozenset({
    "entity_value_search", "gene_value_search", "enum_value_search", "reference_value_search",
})


class V16ToolExecutor:
    def __init__(self, catalog: V16EvidenceCatalog, connection_factory: Callable = get_timed_db):
        self.catalog = catalog
        self.connection_factory = connection_factory
        self.value_tools = ValueTools(catalog, self.query)
        self.db_tools = DatabaseTools(catalog, self.query)

    def query(self, sql, values):
        with RESOURCE_BUDGET.acquire("db"):
            conn, _ = self.connection_factory()
            try:
                return rows_to_dicts(conn.execute(sql, values).fetchall())
            finally:
                conn.close()

    def execute(self, call: ToolCall, *, round_number: int, evidence_id: str) -> EvidenceItem:
        started = time.perf_counter()
        params = call.validated_params()
        concepts = requested_concepts(params.model_dump(mode="json"))
        tables = self.catalog.execution_tables(concepts, params.table_group)
        lineage = EvidenceLineage(
            task_id=call.task_id, tool_call_id=call.id,
            source_evidence_ids=tuple(self._source_ids(params.model_dump(mode="json"))),
        )
        try:
            with RESOURCE_BUDGET.acquire("tool"):
                facts = (
                    self.value_tools.execute(call.tool, params, tables)
                    if call.tool in VALUE_TOOLS
                    else self.db_tools.execute(call.tool, params, tables)
                )
            empty = self._empty(facts)
            return EvidenceItem(
                id=evidence_id, round=round_number,
                kind="empty_evidence" if empty else "content_evidence",
                evidence_role="binding_evidence" if call.tool in VALUE_TOOLS else "answer_evidence",
                status="empty" if empty else "ok", tool=call.tool,
                source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} returned {self._count(facts)} evidence item(s).",
                facts=facts, coverage=EvidenceCoverage(executed_tables=tables), lineage=lineage,
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            )
        except Exception as exc:
            return EvidenceItem(
                id=evidence_id, round=round_number, kind="tool_error_evidence", status="failed",
                evidence_role="rejected_evidence",
                tool=call.tool, source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} failed: {str(exc)[:240]}", facts={},
                coverage=EvidenceCoverage(executed_tables=tables), lineage=lineage,
                reason_code="tool_execution_failure",
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            )

    @staticmethod
    def gate_rejection(call, result, *, round_number, evidence_id):
        return EvidenceItem(
            id=evidence_id, round=round_number, kind="gate_rejected_evidence", status="rejected",
            evidence_role="rejected_evidence",
            tool=call.tool, source_params=call.params,
            summary=f"{call.tool} rejected by gate: {result.reason_code}",
            facts={"offending_path": result.offending_path},
            lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id),
            reason_code=str(result.reason_code or ""),
        )

    @staticmethod
    def execution_error(call, message, *, round_number, evidence_id, reason_code):
        return EvidenceItem(
            id=evidence_id, round=round_number, kind="tool_error_evidence", status="failed",
            evidence_role="rejected_evidence",
            tool=call.tool, source_params=call.params,
            summary=f"{call.tool} failed: {str(message)[:240]}", facts={},
            lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id),
            reason_code=reason_code,
        )

    @staticmethod
    def _source_ids(params):
        result = []
        direct_ref = params.get("value_origin") or (
            params.get("value_from_evidence") or {}
        ).get("evidence_id")
        if direct_ref:
            result.append(direct_ref)
        for scope in [params.get("scope") or (), *(params.get("scopes") or ())]:
            for item in scope:
                evidence_id = item.get("value_origin") or (item.get("value_from_evidence") or {}).get("evidence_id")
                if evidence_id:
                    result.append(evidence_id)
        return result

    @staticmethod
    def _empty(facts):
        return V16ToolExecutor._count(facts) == 0

    @staticmethod
    def _count(facts):
        for key in ("row_count", "total", "count"):
            if key in facts:
                return int(facts[key])
        for key in (
            "rows", "candidates", "ranked_items", "distribution_items", "pairs",
            "comparisons", "fields", "effect_records", "raw_effect_records",
        ):
            if facts.get(key):
                return len(facts[key])
        return 0
