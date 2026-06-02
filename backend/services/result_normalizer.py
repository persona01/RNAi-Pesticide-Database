"""Normalize executed results before sending them to an answer model.

Supports multi-sub-task result normalization with per-subtask metadata.
"""

from .searchable_focus import SearchableFocusBuilder
from .result_digest import ResultDigest


class ResultNormalizer:
    def __init__(self):
        self._focus_builder = SearchableFocusBuilder()

    def normalize(self, question: str, plan: dict, tool_result) -> dict:
        """Normalize a single task result."""
        rows = tool_result.rows
        query_limit = plan.get("limit")
        task_type = str(plan.get("task_type", "")).lower()
        truncated = bool(query_limit) and task_type not in {"count"} and tool_result.row_count >= int(query_limit)
        searchable_focus = self._focus_builder.build(plan)
        try:
            digest = ResultDigest.compute(tool_result, task_type, plan)
        except Exception:
            digest = None

        return {
            "question": question,
            "task_type": plan.get("task_type", ""),
            "tool": tool_result.tool,
            "tables": plan.get("tables", []),
            "filters": plan.get("filters", []),
            "searchable_focus": searchable_focus,
            "select": plan.get("select", []),
            "aggregations": plan.get("aggregations", []),
            "group_by": plan.get("group_by", []),
            "order_by": plan.get("order_by", []),
            "limit": query_limit,
            "query_limit": query_limit,
            "columns": tool_result.columns,
            "rows": rows,
            "sample_rows": digest.sample_rows if digest else rows[:10],
            "digest": digest.to_compact_dict() if digest else None,
            "row_count": tool_result.row_count,
            "empty_result": not rows,
            "truncated": truncated,
            "warnings": tool_result.warnings,
            "subquestion_id": getattr(tool_result, "subquestion_id", None),
            "subquestion_index": getattr(tool_result, "subquestion_index", None),
        }

    def normalize_multi(self, results: list[dict]) -> dict:
        """Normalize multiple sub-task results for unified summarization.

        NOTE: Currently unused by the active pipeline (multi-task now normalizes
        per sub-question). Kept for backward compatibility and potential future use.

        Each result dict should contain:
          - question: str
          - plan: dict
          - tool_result: ToolResult
          - status: str ("success" | "failed")
          - error: str | None
        """
        sub_results = []
        all_rows = []
        all_columns = []
        total_row_count = 0
        any_failed = False
        any_grounded = False

        for i, item in enumerate(results):
            status = item.get("status", "success")
            error = item.get("error")
            question = item.get("question", f"Sub-question {i + 1}")
            plan = item.get("plan", {})
            tool_result = item.get("tool_result")

            if status == "postprocess":
                sub_results.append({
                    "question": question,
                    "sub_index": i,
                    "status": "postprocess",
                    "instruction": "Analyze this question using the preceding grounded sub-results only.",
                    "row_count": 0,
                    "empty_result": True,
                })
            elif status == "success" and tool_result:
                normalized = self.normalize(question, plan, tool_result)
                normalized["sub_index"] = i
                sub_results.append(normalized)
                all_rows.extend(normalized["rows"])
                if not all_columns and normalized["columns"]:
                    all_columns = list(normalized["columns"])
                total_row_count += normalized["row_count"]
                any_grounded = True
            else:
                sub_results.append({
                    "question": question,
                    "sub_index": i,
                    "status": "failed",
                    "error": error or "Unknown error",
                    "row_count": 0,
                    "empty_result": True,
                })
                any_failed = True

        return {
            "multi_task": True,
            "subtask_count": len(results),
            "success_count": sum(1 for r in sub_results if r.get("status") not in {"failed", "postprocess"}),
            "failed_count": sum(1 for r in sub_results if r.get("status") == "failed"),
            "sub_results": sub_results,
            "columns": all_columns,
            "rows": all_rows,
            "sample_rows": all_rows[:10],
            "row_count": total_row_count,
            "query_limit": None,
            "any_grounded": any_grounded,
            "any_failed": any_failed,
        }
