from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any

from services.deepseek_http_client import post_chat_completions
from runtime_env import get_llm_runtime_settings

from .resource_budget import RESOURCE_BUDGET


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


class V16LlmGateway:
    def __init__(self, timeout_seconds: int | None = None, retries: int = 2, emit_status=None, cancel_event=None):
        self.timeout_seconds = int(timeout_seconds or os.getenv("V16_LLM_TIMEOUT_SECONDS", "90"))
        self.retries = max(0, retries)
        self.metrics: list[LlmCallMetric] = []
        self.emit_status = emit_status
        self.cancel_event = cancel_event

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
        input_chars = len(json.dumps(messages, ensure_ascii=False))
        last_error = None
        last_status = 0
        for attempt in range(1, self.retries + 2):
            if self._cancelled():
                raise LlmGatewayError(purpose, "V16_CANCELLED", "Assistant request was cancelled", attempts=attempt - 1)
            try:
                self._emit("llm_waiting", f"purpose={purpose}; attempt={attempt}/{self.retries + 1}")
                with RESOURCE_BUDGET.acquire("llm") as queue_wait_ms:
                    started = time.perf_counter()
                    self._emit("llm_provider_call", f"purpose={purpose}; attempt={attempt}/{self.retries + 1}")
                    response = post_chat_completions(
                        base_url,
                        api_key,
                        {
                            "model": model,
                            "messages": messages,
                            "temperature": 0.1,
                            "response_format": {"type": "json_object"},
                        },
                        timeout=self.timeout_seconds,
                    )
                    provider_ms = round((time.perf_counter() - started) * 1000, 2)
            except Exception as exc:
                last_error = exc
                if attempt <= self.retries:
                    self._emit("llm_retrying", f"purpose={purpose}; next_attempt={attempt + 1}/{self.retries + 1}")
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
                break
            status = int(getattr(response, "status_code", 0) or 0)
            last_status = status
            if status == 429 or status >= 500:
                last_error = RuntimeError(f"provider status {status}")
                if attempt <= self.retries:
                    self._emit("llm_retrying", f"purpose={purpose}; next_attempt={attempt + 1}/{self.retries + 1}")
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            self.metrics.append(LlmCallMetric(
                purpose, queue_wait_ms, provider_ms, input_chars, len(content), attempt, status
            ))
            return json.loads(content)
        raise LlmGatewayError(
            purpose,
            "V16_LLM_PROVIDER_FAILURE",
            str(last_error or "LLM provider failure")[:240],
            status_code=last_status,
            attempts=self.retries + 1,
        )

    def totals(self) -> dict[str, float]:
        return {
            "llm_queue_wait_ms": sum(item.queue_wait_ms for item in self.metrics),
            "llm_provider_ms": sum(item.provider_ms for item in self.metrics),
            "llm_input_chars": sum(item.input_chars for item in self.metrics),
            "llm_output_chars": sum(item.output_chars for item in self.metrics),
        }
