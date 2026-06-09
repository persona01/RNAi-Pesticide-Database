"""Execute only validated tools against the main PostgreSQL database.

Supports sub-task metadata preservation for multi-task pipelines.
"""

from __future__ import annotations

import logging
import os
from uuid import uuid4

from database import get_timed_db, rows_to_dicts

from .ai_indexes import SchemaIndex
from .contracts import CompiledQuery, ToolFailure, ToolResult, ToolSuccess, ValidatedPlan
from .sql_builder import SqlBuilder
from .tool_registry import ToolRegistry


class ToolExecutor:
    def __init__(
        self,
        tool_registry: ToolRegistry | None = None,
        sql_builder: SqlBuilder | None = None,
        schema_index: SchemaIndex | None = None,
    ):
        self.tool_registry = tool_registry or ToolRegistry()
        self.sql_builder = sql_builder or SqlBuilder()
        self.schema_index = schema_index or SchemaIndex()

    def execute(self, plan: ValidatedPlan) -> ToolResult:
        if not isinstance(plan, ValidatedPlan):
            raise TypeError("ToolExecutor.execute requires a ValidatedPlan")

        subplan = plan.subplan
        tool = subplan.tool
        if not self.tool_registry.resolve_name(tool):
            raise ValueError(f"Unsupported tool execution: {tool}")

        try:
            if tool in {"data.query_records", "data.aggregate_records", "data.compare_records"}:
                return self._query(self.sql_builder.build(plan))

            input_obj = subplan.input
            if tool == "data.lookup_schema":
                known_tables = set(self.schema_index.all_tables())
                tables = list(input_obj.tables or known_tables)
                rows = tuple(
                    {"table": table, "columns": self.schema_index.columns_for_table(table)}
                    for table in tables
                    if table in known_tables
                )
                return ToolSuccess(
                    contract_version=plan.contract_version,
                    request_id=plan.request_id,
                    tool=tool,
                    result_kind="schema",
                    subplan_id=subplan.subplan_id,
                    rows=rows,
                )
            if tool == "ui.open_table":
                return ToolSuccess(
                    contract_version=plan.contract_version,
                    request_id=plan.request_id,
                    tool=tool,
                    result_kind="navigation",
                    subplan_id=subplan.subplan_id,
                    metadata={"routes": list(input_obj.routes)},
                )
            if tool in {"assistant.answer_concept", "assistant.summarize_results"}:
                return ToolSuccess(
                    contract_version=plan.contract_version,
                    request_id=plan.request_id,
                    tool=tool,
                    result_kind="text",
                    subplan_id=subplan.subplan_id,
                    metadata={"text": input_obj.text, "domain_concepts": []},
                )
            if tool == "assistant.clarify":
                return ToolSuccess(
                    contract_version=plan.contract_version,
                    request_id=plan.request_id,
                    tool=tool,
                    result_kind="clarification",
                    subplan_id=subplan.subplan_id,
                    metadata={"message": input_obj.message, "options": list(input_obj.options)},
                )
        except Exception as exc:
            logging.getLogger(__name__).exception("Tool execution failed at %s", tool)
            return ToolFailure(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                tool=tool,
                subplan_id=subplan.subplan_id,
                code="TOOL_EXECUTION_FAILED",
                retryable=False,
                stage="execute",
                message=str(exc),
            )
        raise ValueError(f"Unsupported tool execution: {tool}")

    def execute_raw_sql(self, query: str) -> ToolSuccess:
        compiled = CompiledQuery(
            contract_version="2.0",
            request_id=str(uuid4()),
            source_plan_id="raw-sql",
            sql=query,
            params=(),
            tables=(),
            applied_filter_fingerprints=(),
            limit=500,
        )
        return self._query(compiled)

    def _query(self, compiled: CompiledQuery) -> ToolSuccess:
        conn, db_timings = get_timed_db()
        try:
            import time as _time
            _t0 = _time.perf_counter()
            cursor = conn.execute(compiled.sql, compiled.params)
            columns = [item.name for item in cursor.description] if cursor.description else []
            rows_raw = cursor.fetchall()
            rows = rows_to_dicts(rows_raw)
            _mem_limit = int(os.environ.get("MEMORY_SAFETY_LIMIT", "50000"))
            warnings = []
            if len(rows_raw) > _mem_limit:
                logging.getLogger(__name__).warning("Query returned %d rows, exceeds safety limit %d", len(rows_raw), _mem_limit)
                warnings.append(f"Result set has {len(rows_raw)} rows. Consider adding filters.")
            db_timings["query_ms"] = round((_time.perf_counter() - _t0) * 1000, 2)
            return ToolSuccess(
                contract_version=compiled.contract_version,
                request_id=compiled.request_id,
                tool="data.query_records",
                result_kind="rows",
                subplan_id=compiled.source_plan_id,
                columns=tuple(columns),
                rows=tuple(rows),
                warnings=tuple(warnings),
                metadata={
                    "compiled_query_fingerprint": compiled.fingerprint(),
                    "generated_sql": compiled.sql,
                    "db_timings": db_timings,
                },
            )
        finally:
            conn.close()
