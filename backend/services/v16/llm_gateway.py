from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL
from services.deepseek_http_client import post_chat_completions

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
    def __init__(self, timeout_seconds: int | None = None, retries: int = 2):
        self.timeout_seconds = int(timeout_seconds or os.getenv("V16_LLM_TIMEOUT_SECONDS", "90"))
        self.retries = max(0, retries)
        self.metrics: list[LlmCallMetric] = []

    def __call__(self, purpose: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        if not DEEPSEEK_API_KEY:
            raise LlmGatewayError(purpose, "V16_API_KEY_MISSING", "AI API key is not configured")
        input_chars = len(json.dumps(messages, ensure_ascii=False))
        last_error = None
        last_status = 0
        for attempt in range(1, self.retries + 2):
            try:
                with RESOURCE_BUDGET.acquire("llm") as queue_wait_ms:
                    started = time.perf_counter()
                    response = post_chat_completions(
                        DEEPSEEK_API_BASE,
                        DEEPSEEK_API_KEY,
                        {
                            "model": DEEPSEEK_MODEL,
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
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
                break
            status = int(getattr(response, "status_code", 0) or 0)
            last_status = status
            if status == 429 or status >= 500:
                last_error = RuntimeError(f"provider status {status}")
                if attempt <= self.retries:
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
