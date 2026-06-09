"""Execute only validated tools against the main PostgreSQL database.

Supports sub-task metadata preservation for multi-task pipelines.
"""

from __future__ import annotations

import logging
import os

from dataclasses import dataclass, field

from database import get_db, get_timed_db, rows_to_dicts

from .sql_builder import SqlBuilder
from .tool_registry import ToolRegistry


@dataclass
class ToolResult:
    tool: str
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)
    # Multi-task metadata
    subquestion_id: str | None = None
    subquestion_index: int | None = None

    @property
    def row_count(self):
        return len(self.rows)

    def to_dict(self):
        result = {
            "tool": self.tool,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "warnings": self.warnings,
        }
        if self.subquestion_id:
            result["subquestion_id"] = self.subquestion_id
        if self.subquestion_index is not None:
            result["subquestion_index"] = self.subquestion_index
        return result


class ToolExecutor:
    def __init__(self, tool_registry: ToolRegistry | None = None):
        self.tool_registry = tool_registry or ToolRegistry()

    def execute(self, plan: dict):
        tool = plan.get("tool")
        resolved_tool = self.tool_registry.resolve_name(tool) or tool
        if resolved_tool in {"data.query_records", "data.aggregate_records", "data.compare_records"}:
            sql_plan = _to_legacy_sql_plan(plan)
            query, params = SqlBuilder().build(sql_plan)
            result = self._query(query, params)
            result.extra["generated_sql"] = query
            result.tool = tool or resolved_tool
            return result
        if resolved_tool == "ui.open_table":
            input_obj = _input_obj(plan)
            routes = input_obj.get("routes", plan.get("routes", []))
            return ToolResult(tool=tool or resolved_tool, rows=routes, extra={"routes": routes})
        if resolved_tool in {"assistant.answer_concept", "assistant.summarize_results"}:
            input_obj = _input_obj(plan)
            return ToolResult(tool=tool or resolved_tool, extra={"text": input_obj.get("text", plan.get("text", "")), "domain_concepts": []})
        if resolved_tool == "assistant.clarify":
            input_obj = _input_obj(plan)
            return ToolResult(tool=tool or resolved_tool, extra={"message": input_obj.get("message", plan.get("message", "Please provide more information to continue."))})
        raise ValueError(f"Unsupported tool execution: {tool}")

    def execute_raw_sql(self, query: str):
        return self._query(query, ())

    def _query(self, query: str, params):
        conn, db_timings = get_timed_db()
        try:
            import time as _time
            _t0 = _time.perf_counter()
            cursor = conn.execute(query, params)
            columns = [item.name for item in cursor.description] if cursor.description else []
            rows_raw = cursor.fetchall()
            rows = rows_to_dicts(rows_raw)
            _mem_limit = int(os.environ.get("MEMORY_SAFETY_LIMIT", "50000"))
            if len(rows_raw) > _mem_limit:
                logging.getLogger(__name__).warning("Query returned %d rows, exceeds safety limit %d", len(rows_raw), _mem_limit)
                result = ToolResult(tool="sql_query", columns=columns, rows=rows, warnings=[f"Result set has {len(rows_raw)} rows. Consider adding filters."])
            else:
                result = ToolResult(tool="sql_query", columns=columns, rows=rows)
            db_timings["query_ms"] = round((_time.perf_counter() - _t0) * 1000, 2)
            result.extra["db_timings"] = db_timings
            return result
        finally:
            conn.close()


def _input_obj(plan: dict) -> dict:
    value = plan.get("input")
    return value if isinstance(value, dict) else {}


def _to_legacy_sql_plan(plan: dict) -> dict:
    input_obj = _input_obj(plan)
    if not input_obj:
        fixed = dict(plan)
        fixed["tool"] = "sql_query"
        return fixed
    return {
        "tool": "sql_query",
        "task_type": input_obj.get("task_type") or plan.get("task_type") or plan.get("intent"),
        "tables": list(input_obj.get("tables") or []),
        "filters": list(input_obj.get("filters") or []),
        "select": list(input_obj.get("select") or []),
        "group_by": list(input_obj.get("group_by") or []),
        "aggregations": list(input_obj.get("aggregations") or []),
        "order_by": list(input_obj.get("order_by") or []),
        "limit": input_obj.get("limit"),
    }
