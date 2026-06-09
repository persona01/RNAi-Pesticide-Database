"""Normalize executed results before sending them to an answer model.

Supports multi-sub-task result normalization with per-subtask metadata.
"""

from .contracts import ToolSuccess, ValidatedPlan
from .searchable_focus import SearchableFocusBuilder
from .result_digest import ResultDigest


class ResultNormalizer:
    def __init__(self):
        self._focus_builder = SearchableFocusBuilder()

    def normalize(self, question: str, plan: ValidatedPlan, tool_result: ToolSuccess) -> dict:
        """Normalize a single task result."""
        if not isinstance(plan, ValidatedPlan) or not isinstance(tool_result, ToolSuccess):
            raise TypeError("ResultNormalizer.normalize requires ValidatedPlan and ToolSuccess")
        rows = tool_result.rows
        subplan = plan.subplan
        input_obj = subplan.input.model_dump(mode="python")
        task_type = subplan.intent
        focus_plan = {"tool": subplan.tool, "intent": task_type, "input": input_obj}
        searchable_focus = self._focus_builder.build(plan, question)
        try:
            digest = ResultDigest.compute(tool_result, task_type, focus_plan)
        except Exception:
            import logging; logging.getLogger(__name__).warning("ResultDigest.compute failed", exc_info=True)
            digest = None

        return {
            "question": question,
            "task_type": task_type,
            "tool": tool_result.tool,
            "tables": input_obj.get("tables", []),
            "filters": input_obj.get("filters", []),
            "searchable_focus": searchable_focus,
            "select": input_obj.get("select", []),
            "aggregations": input_obj.get("aggregations", []),
            "group_by": input_obj.get("group_by", []),
            "order_by": input_obj.get("order_by", []),
            "limit": input_obj.get("limit"),
            "columns": tool_result.columns,
            "rows": rows,
            "sample_rows": digest.sample_rows if digest else rows[:10],
            "digest": digest.to_compact_dict() if digest else None,
            "row_count": tool_result.row_count,
            "empty_result": not rows,
            "warnings": tool_result.warnings,
            "subplan_id": tool_result.subplan_id,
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
        request_id = ""

        for i, item in enumerate(results):
            status = item.get("status", "success")
            error = item.get("error")
            question = item.get("question", f"Sub-question {i + 1}")
            plan = item.get("plan", {})
            tool_result = item.get("tool_result")
            if isinstance(plan, ValidatedPlan):
                request_id = request_id or plan.request_id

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
            "request_id": request_id,
            "multi_task": True,
            "subtask_count": len(results),
            "success_count": sum(1 for r in sub_results if r.get("status") not in {"failed", "postprocess"}),
            "failed_count": sum(1 for r in sub_results if r.get("status") == "failed"),
            "sub_results": sub_results,
            "columns": all_columns,
            "rows": all_rows,
            "sample_rows": all_rows[:10],
            "row_count": total_row_count,

            "any_grounded": any_grounded,
            "any_failed": any_failed,
        }
