from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from .common import ContractModel
from .response import AssistantResponse


class StatusPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: str
    detail: str = ""


class ToolStartedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    tool: str
    subplan_id: str | None = None
    summary: str = ""


class ContentDeltaPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    content: str


class FailurePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    code: str
    message: str
    retryable: bool
    details: dict[str, Any] = Field(default_factory=dict)


class StatusEvent(ContractModel):
    sequence: int = Field(ge=0)
    event: Literal["status"] = "status"
    payload: StatusPayload


class ToolStartedEvent(ContractModel):
    sequence: int = Field(ge=0)
    event: Literal["tool_started"] = "tool_started"
    payload: ToolStartedPayload


class ContentDeltaEvent(ContractModel):
    sequence: int = Field(ge=0)
    event: Literal["content_delta"] = "content_delta"
    payload: ContentDeltaPayload


class CompleteEvent(ContractModel):
    sequence: int = Field(ge=0)
    event: Literal["complete"] = "complete"
    payload: AssistantResponse


class FailedEvent(ContractModel):
    sequence: int = Field(ge=0)
    event: Literal["failed"] = "failed"
    payload: FailurePayload


SseEnvelope = Annotated[
    Union[StatusEvent, ToolStartedEvent, ContentDeltaEvent, CompleteEvent, FailedEvent],
    Field(discriminator="event"),
]
