from __future__ import annotations

import json
import os
import time
import requests
from dataclasses import dataclass
from enum import Enum
from typing import Any

from services.deepseek_http_client import post_chat_completions
from runtime_env import get_llm_runtime_settings

from .resource_budget import RESOURCE_BUDGET, ResourceCancelledError


class _DefaultTimeout(Enum):
    VALUE = "default"


_DEFAULT_TIMEOUT = _DefaultTimeout.VALUE


@dataclass(frozen=True)
class LlmCallMetric:
    purpose: str
    queue_wait_ms: float
    provider_ms: float
    input_chars: int
    output_chars: int
    attempts: int
    status_code: int


class LlmGatewayError(RuntimeError):
    def __init__(self, purpose: str, code: str, message: str, *, status_code=0, attempts=0):
        super().__init__(message)
        self.purpose = purpose
        self.code = code
        self.status_code = status_code
        self.attempts = attempts


class LlmGateway:
    def __init__(
        self,
        timeout_seconds: float | None | _DefaultTimeout = _DEFAULT_TIMEOUT,
        retries: int = 1,
        emit_status=None,
        cancel_event=None,
        *,
        queue_timeout_seconds: float | None | _DefaultTimeout = _DEFAULT_TIMEOUT,
    ):
        # Omission preserves V16 defaults; explicit None disables the deadline.
        self.timeout_seconds: float | None = (
            int(os.getenv("V16_LLM_TIMEOUT_SECONDS", "90"))
            if isinstance(timeout_seconds, _DefaultTimeout)
            else timeout_seconds
        )
        self.queue_timeout_seconds: float | None = (
            (None if self.timeout_seconds is None else 30.0)
            if isinstance(queue_timeout_seconds, _DefaultTimeout)
            else queue_timeout_seconds
        )
        self.retries = max(0, retries)
        self.metrics: list[LlmCallMetric] = []
        self.emit_status = emit_status
        self.cancel_event = cancel_event
        self.report_mode = False

    def set_status_hooks(self, emit_status=None, cancel_event=None) -> None:
        self.emit_status = emit_status
        self.cancel_event = cancel_event

    def _emit(self, status: str, detail: str = "") -> None:
        if self.emit_status is None:
            return
        try:
            self.emit_status(status, detail)
        except Exception:
            return

    def _cancelled(self) -> bool:
        return bool(self.cancel_event and self.cancel_event.is_set())

    def __call__(self, purpose: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        settings = get_llm_runtime_settings()
        api_key = str(settings["api_key"] or "")
        if not api_key:
            raise LlmGatewayError(purpose, "V16_API_KEY_MISSING", "AI API key is not configured")
        base_url = str(settings["base_url"] or "")
        model = str(settings["model"] or "")
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        # V4 enables thinking by default. These stages produce bounded routing
        # and semantic-review contracts; retain normal reasoning for composition.
        if purpose == "network_analysis":
            payload["thinking"] = {"type": "disabled"}
        elif (purpose in {"planner", "judge"} or (purpose == "composer" and not self.report_mode)) and model.startswith(("deepseek-v4", "deepseek-flash")):
            mode = os.getenv(f"V16_{purpose.upper()}_THINKING", "disabled").strip().lower()
            if mode not in {"enabled", "disabled"}:
                raise ValueError(f"V16_{purpose.upper()}_THINKING must be enabled or disabled")
            payload["thinking"] = {"type": mode}
        input_chars = len(json.dumps(messages, ensure_ascii=False))
        last_error = None
        last_status = 0
        for attempt in range(1, self.retries + 2):
            if self._cancelled():
                raise LlmGatewayError(purpose, "V16_CANCELLED", "Assistant request was cancelled", attempts=attempt - 1)
            try:
                self._emit("llm_waiting", f"purpose={purpose}; attempt={attempt}/{self.retries + 1}")
                with RESOURCE_BUDGET.acquire(
                    "llm", timeout=self.queue_timeout_seconds, cancel_event=self.cancel_event,
                ) as queue_wait_ms:
                    started = time.perf_counter()
                    self._emit("llm_provider_call", f"purpose={purpose}; attempt={attempt}/{self.retries + 1}")
                    response = post_chat_completions(
                        base_url,
                        api_key,
                        payload,
                        timeout=self.timeout_seconds,
                    )
                    provider_ms = round((time.perf_counter() - started) * 1000, 2)
            except ResourceCancelledError as exc:
                raise LlmGatewayError(
                    purpose, "V16_CANCELLED", "Assistant request was cancelled", attempts=attempt - 1,
                ) from exc
            except Exception as exc:
                last_error = exc
                if attempt <= self.retries and isinstance(exc, requests.exceptions.ConnectTimeout):
                    self._emit("llm_retrying", f"purpose={purpose}; next_attempt={attempt + 1}/{self.retries + 1}")
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
                break
            if self._cancelled():
                raise LlmGatewayError(purpose, "V16_CANCELLED", "Assistant request was cancelled", attempts=attempt)
            status = int(getattr(response, "status_code", 0) or 0)
            last_status = status
            if status in {429, 500, 502, 503, 504}:
                last_error = RuntimeError(f"provider status {status}")
                if attempt <= self.retries:
                    self._emit("llm_retrying", f"purpose={purpose}; next_attempt={attempt + 1}/{self.retries + 1}")
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
            if status >= 400:
                # A rejected request must stay inside the gateway contract: the
                # provider's own message is the only actionable diagnostic, and
                # a raw HTTPError would escape the pipeline as a generic failure.
                detail = str(getattr(response, "text", "") or "").strip().replace("\n", " ")[:240]
                raise LlmGatewayError(
                    purpose, "V16_LLM_PROVIDER_REJECTED",
                    f"Provider rejected the request (status {status}): {detail}".strip(),
                    status_code=status, attempts=attempt,
                )
            choice = response.json()["choices"][0]
            content = choice["message"].get("content")
            self.metrics.append(LlmCallMetric(
                purpose, queue_wait_ms, provider_ms, input_chars,
                len(content) if isinstance(content, str) else 0, attempt, status
            ))
            # A length stop is incomplete even when the prefix is valid JSON.
            # Reasoning is never a substitute for the user-visible body.
            if choice.get("finish_reason") == "length":
                raise LlmGatewayError(
                    purpose, "V16_LLM_TRUNCATED", "LLM response was truncated (finish_reason=length)",
                    status_code=status, attempts=attempt,
                )
            if content is None or (isinstance(content, str) and not content.strip()):
                raise LlmGatewayError(
                    purpose, "V16_LLM_EMPTY_CONTENT", "LLM response body is empty",
                    status_code=status, attempts=attempt,
                )
            if not isinstance(content, str):
                raise LlmGatewayError(
                    purpose, "V16_LLM_INVALID_JSON", "LLM response body must be a JSON object encoded as text",
                    status_code=status, attempts=attempt,
                )
            try:
                result = json.loads(content)
            except json.JSONDecodeError:
                raise LlmGatewayError(
                    purpose, "V16_LLM_INVALID_JSON", "LLM response body is not valid JSON",
                    status_code=status, attempts=attempt,
                ) from None
            if not isinstance(result, dict):
                raise LlmGatewayError(
                    purpose, "V16_LLM_INVALID_JSON", "LLM response body must be a JSON object",
                    status_code=status, attempts=attempt,
                )
            return result
        raise LlmGatewayError(
            purpose,
            "V16_LLM_PROVIDER_FAILURE",
            str(last_error or "LLM provider failure")[:240],
            status_code=last_status,
            attempts=attempt,
        )

    def totals(self) -> dict[str, float]:
        return {
            "llm_queue_wait_ms": sum(item.queue_wait_ms for item in self.metrics),
            "llm_provider_ms": sum(item.provider_ms for item in self.metrics),
            "llm_input_chars": sum(item.input_chars for item in self.metrics),
            "llm_output_chars": sum(item.output_chars for item in self.metrics),
        }
