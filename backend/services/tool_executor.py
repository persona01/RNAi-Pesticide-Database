"""Execute only validated tools against the main PostgreSQL database."""

from __future__ import annotations

from dataclasses import dataclass, field

from database import get_db, rows_to_dicts

from .sql_builder import SqlBuilder


@dataclass
class ToolResult:
    tool: str
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)

    @property
    def row_count(self):
        return len(self.rows)

    def to_dict(self):
        return {
            "tool": self.tool,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "warnings": self.warnings,
        }


class ToolExecutor:
    def execute(self, plan: dict):
        tool = plan.get("tool")
        if tool == "sql_query":
            query, params = SqlBuilder().build(plan)
            result = self._query(query, params)
            result.extra["generated_sql"] = query
            return result
        if tool == "open_table":
            return ToolResult(tool="open_table", rows=plan.get("routes", []), extra={"routes": plan.get("routes", [])})
        if tool == "answer":
            return ToolResult(tool="answer", extra={"text": plan.get("text", ""), "domain_concepts": []})
        return ToolResult(tool="clarify", extra={"message": plan.get("message", "Could you clarify your request?")})

    def execute_raw_sql(self, query: str):
        return self._query(query, ())

    def _query(self, query: str, params):
        conn = get_db()
        try:
            cursor = conn.execute(query, params)
            columns = [item.name for item in cursor.description] if cursor.description else []
            return ToolResult(tool="sql_query", columns=columns, rows=rows_to_dicts(cursor.fetchall()))
        finally:
            conn.close()
