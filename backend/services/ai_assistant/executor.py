from __future__ import annotations

import time
from typing import Callable

from pydantic import ValidationError

from database import get_timed_db, rows_to_dicts
from services.data_exposure_policy import safe_error_message

from .catalog import EvidenceCatalog
from .contracts import (
    EvidenceCoverage,
    EvidenceItem,
    EvidenceLineage,
    SemanticProvenance,
    ToolCall,
    validate_tool_facts,
)
from .evidence_usage import EvidenceRole, default_evidence_role
from .tool_specs import TOOL_SPEC_REGISTRY
from .resource_budget import RESOURCE_BUDGET
from .value_tools import ValueTools
from .db_tools import DatabaseTools
from .workbench_tool_contracts import (
    WORKBENCH_TOOLS, context_value,
    validate_workbench_access, validate_workbench_result,
    workbench_source_sets,
)


VALUE_TOOLS = frozenset({
    "entity_value_search", "gene_value_search", "enum_value_search", "reference_value_search",
})


class ToolExecutor:
    def __init__(self, catalog: EvidenceCatalog, connection_factory: Callable = get_timed_db,
                 *, analysis_context=None, evidence_by_id=None):
        self.catalog = catalog
        self.analysis_context = analysis_context
        self.evidence_by_id = evidence_by_id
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

    def execute(self, call: ToolCall, *, round_number: int, evidence_id: str,
                analysis_context=None, evidence_by_id=None) -> EvidenceItem:
        return self.execute_many(
            call, round_number=round_number, evidence_id=evidence_id,
            analysis_context=analysis_context, evidence_by_id=evidence_by_id,
        )[0]

    def execute_many(
        self,
        call: ToolCall,
        *,
        round_number: int,
        evidence_id: str,
        evidence_role: EvidenceRole | None = None,
        semantic_provenance: SemanticProvenance | None = None,
        analysis_context=None,
        evidence_by_id=None,
    ) -> tuple[EvidenceItem, ...]:
        started = time.perf_counter()
        params = call.validated_params()
        if call.tool in WORKBENCH_TOOLS:
            return self._execute_workbench(
                call, params, round_number=round_number, evidence_id=evidence_id,
                semantic_provenance=semantic_provenance, started=started,
                analysis_context=analysis_context if analysis_context is not None else self.analysis_context,
                evidence_by_id=evidence_by_id if evidence_by_id is not None else self.evidence_by_id,
            )
        if call.tool == "graph_evidence_query":
            return self._execute_graph(
                call, params, round_number=round_number, evidence_id=evidence_id,
                semantic_provenance=semantic_provenance, started=started,
            )
        params_json = params.model_dump(mode="json")
        concepts = set(
            TOOL_SPEC_REGISTRY.bound_field_concepts(call.tool, params_json)
        ) or {"id"}
        if call.tool == "text_field_search":
            search_concepts = set(params.search_fields)
            tables = self.catalog.text_execution_tables(
                search_concepts,
                concepts - search_concepts,
                params.table_group,
            )
        else:
            tables = self.catalog.execution_tables(concepts, params.table_group)
        lineage = EvidenceLineage(
            task_id=call.task_id, tool_call_id=call.id,
            source_evidence_ids=tuple(self._source_ids(params.model_dump(mode="json"))),
            semantic_provenance=semantic_provenance,
        )
        try:
            with RESOURCE_BUDGET.acquire("tool"):
                facts = (
                    self.value_tools.execute(call.tool, params, tables)
                    if call.tool in VALUE_TOOLS
                    else self.db_tools.execute(call.tool, params, tables)
                )
                facts = validate_tool_facts(call.tool, facts)
            kind, status = self._evidence_state(facts)
            role = evidence_role or default_evidence_role(call)
            item = EvidenceItem(
                id=evidence_id, round=round_number,
                kind=kind,
                evidence_role=role,
                status=status, tool=call.tool,
                source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} returned {self._count(facts)} evidence item(s).",
                facts=facts, coverage=EvidenceCoverage(executed_tables=tables), lineage=lineage,
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            return (item,)
        except ValidationError as exc:
            return (EvidenceItem(
                id=evidence_id, round=round_number, kind="tool_error_evidence", status="failed",
                evidence_role="rejected_evidence",
                tool=call.tool, source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} returned evidence that violated its output contract.",
                facts={"contract_errors": len(exc.errors())},
                coverage=EvidenceCoverage(executed_tables=tables), lineage=lineage,
                reason_code="tool_contract_violation",
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            ),)
        except Exception as exc:
            return (EvidenceItem(
                id=evidence_id, round=round_number, kind="tool_error_evidence", status="failed",
                evidence_role="rejected_evidence",
                tool=call.tool, source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} failed: {safe_error_message(exc, 'Tool execution failed.')[:240]}", facts={},
                coverage=EvidenceCoverage(executed_tables=tables), lineage=lineage,
                reason_code="tool_execution_failure",
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            ),)

    def _workbench_graph_snapshot(self, analysis_context):
        """Published facts for this report's own papers; absence is not an error."""
        snapshot = getattr(analysis_context, "snapshot", None)
        submissions = tuple(getattr(analysis_context, "authorized_submission_ids", ()) or ())
        if snapshot is None or not submissions:
            return None
        if not any(getattr(material, "kind", "") == "paper" for material in snapshot.materials):
            return None
        from services.data_association.providers import PublishedGraphProvider
        try:
            with RESOURCE_BUDGET.acquire("db"):
                conn, _ = self.connection_factory()
                try:
                    return PublishedGraphProvider(
                        conn, authorized_submission_ids=submissions,
                        include_public_records=False).load()
                finally:
                    conn.close()
        except Exception:
            # The frozen material stays citable; only its graph relations are missing.
            return None

    def _execute_workbench(self, call, params, *, round_number, evidence_id,
                           semantic_provenance, started, analysis_context, evidence_by_id):
        try:
            resolved = validate_workbench_access(params, analysis_context, evidence_by_id)
            report_id = str(context_value(analysis_context, "report_id"))
            if not evidence_id.startswith(f"{report_id}:"):
                raise ValueError("workbench_report_scope_mismatch")
            from .workbench_tools import execute_workbench_tool
            graph_snapshot = (self._workbench_graph_snapshot(analysis_context)
                              if call.tool == "material_evidence_query" else None)
            with RESOURCE_BUDGET.acquire("tool"):
                facts = execute_workbench_tool(call, params, analysis_context, resolved,
                                               graph_snapshot=graph_snapshot)
                if hasattr(facts, "model_dump"):
                    facts = facts.model_dump(mode="json")
                facts = validate_tool_facts(call.tool, facts)
                validate_workbench_result(call.tool, params, facts, analysis_context)
                facts["parameters"]["source_sets"] = sorted(workbench_source_sets(params, resolved))
                facts = validate_tool_facts(call.tool, facts)
            kind, status = self._evidence_state(facts)
            tables = ()
            return (EvidenceItem(
                id=evidence_id, round=round_number, kind=kind, status=status,
                tool=call.tool, source_params=params.model_dump(mode="json"),
                summary=f"{call.tool} returned {facts['returned_count']} evidence unit(s).",
                facts=facts, coverage=EvidenceCoverage(executed_tables=tables),
                lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id,
                    source_evidence_ids=tuple(resolved), semantic_provenance=semantic_provenance),
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            ),)
        except Exception as exc:
            reason = str(exc) if isinstance(exc, ValueError) and str(exc).startswith("workbench_") else (
                "tool_contract_violation" if isinstance(exc, ValidationError) else "tool_execution_failure")
            return (self.execution_error(call, "Workbench evidence execution failed.",
                round_number=round_number, evidence_id=evidence_id, reason_code=reason),)

    def _execute_graph(self, call, params, *, round_number, evidence_id, semantic_provenance, started):
        from .graph_tools import execute_public_graph, expansion_facts

        try:
            with RESOURCE_BUDGET.acquire("tool"), RESOURCE_BUDGET.acquire("db"):
                conn, _ = self.connection_factory()
                try:
                    expansion = execute_public_graph(conn, params, call_id=call.id, task_id=call.task_id)
                finally:
                    conn.close()
            if expansion.status in {"failed", "unsupported_query"}:
                return (self.execution_error(
                    call, "Published graph evidence could not be retrieved.",
                    round_number=round_number, evidence_id=evidence_id,
                    reason_code=(expansion.error or {}).get("code", "graph_query_failed"),
                ),)
            facts = expansion_facts(expansion)
            kind, status = self._evidence_state(facts)
            return (EvidenceItem(
                id=evidence_id, round=round_number, kind=kind, status=status,
                tool=call.tool, source_params=params.model_dump(mode="json"),
                summary=f"Published public graph returned {expansion.returned_count} evidence unit(s).",
                facts=facts, coverage=EvidenceCoverage(executed_tables=self.catalog.table_groups["all_rnai_tables"]),
                lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id,
                                        semantic_provenance=semantic_provenance),
                elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            ),)
        except Exception:
            return (self.execution_error(
                call, "Published graph evidence could not be retrieved.",
                round_number=round_number, evidence_id=evidence_id, reason_code="graph_query_failed",
            ),)

    @staticmethod
    def gate_rejection(call, result, *, round_number, evidence_id):
        return EvidenceItem(
            id=evidence_id, round=round_number, kind="gate_rejected_evidence", status="rejected",
            evidence_role="rejected_evidence",
            tool=call.tool, source_params=call.params,
            summary=f"{call.tool} rejected by gate: {result.reason_code}",
            facts={
                "offending_path": result.offending_path,
                "gate_decision": result.decision,
            },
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
        return ToolExecutor._count(facts) == 0

    @staticmethod
    def _evidence_state(facts):
        if "returned_count" in facts and "total_count" in facts:
            returned_count = int(facts["returned_count"])
            total_count = int(facts["total_count"])
            if total_count == 0:
                return "empty_evidence", "empty"
            if returned_count == 0:
                return "content_evidence", "page_out_of_range"
        if ToolExecutor._empty(facts):
            return "empty_evidence", "empty"
        return "content_evidence", "ok"

    @staticmethod
    def _count(facts):
        for key in ("row_count", "total", "count"):
            if key in facts:
                return int(facts[key])
        for key in (
            "rows", "candidates", "ranked_items", "distribution_items", "pairs", "tuple_items",
            "comparisons", "fields", "effect_records", "raw_effect_records",
        ):
            if facts.get(key):
                return len(facts[key])
        return 0
