"""Build strict v2 assistant responses from validated tool results."""

from __future__ import annotations

from .answer_summarizer import AnswerSummarizer
from .contracts import (
    AnswerResponse,
    AssistantResponse,
    ClarificationResponse,
    DataResultResponse,
    ErrorResponse,
    NavigationResponse,
    ToolFailure,
    ToolSuccess,
    ValidatedPlan,
)
from .result_normalizer import ResultNormalizer
from .searchable_focus import SearchableFocusBuilder


DISPLAY_SAFETY_CAP = 500


class ResponseSynthesizer:
    def __init__(self):
        self._normalizer = ResultNormalizer()
        self._summarizer = AnswerSummarizer()
        self._focus_builder = SearchableFocusBuilder()

    @staticmethod
    def _display_limit(row_count: int, plan_limit: int | None = None) -> int:
        if row_count <= 4:
            return row_count
        return min(min(plan_limit or 50, DISPLAY_SAFETY_CAP), row_count)

    def synthesize(
        self,
        plan: ValidatedPlan,
        tool_result: ToolSuccess | ToolFailure,
        original_query: str = "",
        conversation_history=None,
    ) -> AssistantResponse:
        if not isinstance(plan, ValidatedPlan):
            raise TypeError("ResponseSynthesizer.synthesize requires a ValidatedPlan")
        if isinstance(tool_result, ToolFailure):
            return ErrorResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                code=tool_result.code,
                message=tool_result.message,
                retryable=tool_result.retryable,
                metadata={"stage": tool_result.stage, "subplan_id": tool_result.subplan_id},
            )
        if not isinstance(tool_result, ToolSuccess):
            return ErrorResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                code="MISSING_TOOL_RESULT",
                message="Executor returned no validated tool result.",
                retryable=False,
            )

        subplan = plan.subplan
        input_obj = subplan.input.model_dump(mode="python")
        if tool_result.result_kind in {"rows", "schema"}:
            normalized = self._normalizer.normalize(original_query, plan, tool_result)
            summary = self._summarizer.summarize_structured(normalized)
            row_count = tool_result.row_count
            display_limit = self._display_limit(row_count, input_obj.get("limit"))
            searchable_focus = self._focus_builder.build(plan, original_query)
            return DataResultResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                content=summary["answer"],
                markdown=summary["markdown"],
                tool=tool_result.tool,
                subplan_id=tool_result.subplan_id,
                columns=tool_result.columns,
                rows=tool_result.rows[:display_limit],
                row_count=row_count,
                warnings=tool_result.warnings,
                sql=tool_result.metadata.get("generated_sql"),
                followup_questions=tuple(summary.get("followup_questions") or ()),
                searchable_focus=tuple(searchable_focus),
                metadata={
                    "tool": tool_result.tool,
                    "display_limit": display_limit,
                    "truncated": row_count > display_limit,
                    "tables": input_obj.get("tables", []),
                    "summarizer": summary["summarizer"],
                    "summarizer_error": summary["summarizer_error"],
                },
            )
        if tool_result.result_kind == "navigation":
            routes = tuple(tool_result.metadata.get("routes") or ())
            return NavigationResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                routes=routes,
                message=f"Open {len(routes)} matching table view(s).",
                metadata={"tool": tool_result.tool},
            )
        if tool_result.result_kind == "clarification":
            return ClarificationResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                message=str(tool_result.metadata.get("message") or ""),
                options=tuple(tool_result.metadata.get("options") or ()),
                metadata={"tool": tool_result.tool},
            )
        if tool_result.result_kind == "text":
            text = str(tool_result.metadata.get("text") or "")
            followups = self._summarizer.generate_followup_questions(
                {
                    "question": original_query,
                    "answer": text,
                    "tool": tool_result.tool,
                    "domain_concepts": tool_result.metadata.get("domain_concepts", []),
                }
            )
            return AnswerResponse(
                contract_version=plan.contract_version,
                request_id=plan.request_id,
                content=text,
                markdown=text,
                followup_questions=tuple(followups.get("followup_questions") or ()),
                sources=tuple(tool_result.metadata.get("domain_concepts") or ()),
                metadata={"tool": tool_result.tool},
            )
        return ErrorResponse(
            contract_version=plan.contract_version,
            request_id=plan.request_id,
            code="UNKNOWN_RESULT_KIND",
            message=f"Unsupported result kind: {tool_result.result_kind}",
            retryable=False,
        )

    def synthesize_multi(self, multi_result: dict, conversation_history=None) -> AssistantResponse:
        request_id = str(multi_result.get("request_id") or "")
        if not request_id:
            raise ValueError("multi_result.request_id is required")
        sub_results = list(multi_result.get("sub_results") or ())
        success_results = [item for item in sub_results if item.get("status") not in {"failed", "postprocess"}]
        if not success_results:
            return ErrorResponse(
                contract_version="2.0",
                request_id=request_id,
                code="NO_GROUNDED_RESULTS",
                message="No subplan produced a grounded result.",
                retryable=False,
            )
        summary = self._summarizer.summarize_multi(multi_result, conversation_history=conversation_history)
        return AnswerResponse(
            contract_version="2.0",
            request_id=request_id,
            content=summary["answer"],
            markdown=summary["markdown"],
            followup_questions=tuple(summary.get("followup_questions") or ()),
            metadata={
                "tools": sorted({str(item.get("tool")) for item in success_results if item.get("tool")}),
                "multi_task": True,
                "subtask_count": len(sub_results),
                "success_count": len(success_results),
                "failed_count": sum(1 for item in sub_results if item.get("status") == "failed"),
            },
        )
