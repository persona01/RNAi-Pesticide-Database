from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from .common import ContractModel


class ResponseBase(ContractModel):
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResponseNestedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AnswerResponse(ResponseBase):
    kind: Literal["answer"] = "answer"
    content: str
    markdown: str
    followup_questions: tuple[str, ...] = ()
    sources: tuple[dict[str, Any], ...] = ()
    data_results: tuple["AnswerDataResult", ...] = ()
    searchable_focus: tuple[dict[str, Any], ...] = ()


class AnswerDataResult(ResponseNestedModel):
    tool: str
    subplan_id: str
    columns: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]
    row_count: int
    warnings: tuple[str, ...] = ()
    sql: str | None = None


class ClarificationResponse(ResponseBase):
    kind: Literal["clarification"] = "clarification"
    message: str
    options: tuple[dict[str, str], ...] = ()


class DataResultResponse(ResponseBase):
    kind: Literal["data_result"] = "data_result"
    content: str
    markdown: str
    tool: str
    subplan_id: str
    columns: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]
    row_count: int
    warnings: tuple[str, ...] = ()
    sql: str | None = None
    followup_questions: tuple[str, ...] = ()
    searchable_focus: tuple[dict[str, Any], ...] = ()


class NavigationResponse(ResponseBase):
    kind: Literal["navigation"] = "navigation"
    routes: tuple[str, ...]
    message: str


class ErrorResponse(ResponseBase):
    kind: Literal["error"] = "error"
    code: str
    message: str
    retryable: bool


AssistantResponse = Annotated[
    Union[
        AnswerResponse, ClarificationResponse, DataResultResponse,
        NavigationResponse, ErrorResponse,
    ],
    Field(discriminator="kind"),
]
