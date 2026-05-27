"""Normalize executed results before sending them to an answer model."""


class ResultNormalizer:
    def normalize(self, question: str, plan: dict, tool_result) -> dict:
        rows = tool_result.rows
        return {
            "question": question,
            "task_type": plan.get("task_type", ""),
            "tool": tool_result.tool,
            "tables": plan.get("tables", []),
            "filters": plan.get("filters", []),
            "select": plan.get("select", []),
            "aggregations": plan.get("aggregations", []),
            "group_by": plan.get("group_by", []),
            "order_by": plan.get("order_by", []),
            "limit": plan.get("limit"),
            "columns": tool_result.columns,
            "rows": rows,
            "sample_rows": rows[:10],
            "row_count": tool_result.row_count,
            "empty_result": not rows,
            "truncated": False,
            "warnings": tool_result.warnings,
        }
