import base64
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

import httpx
from openai import OpenAI

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL

logger = logging.getLogger(__name__)

_MAX_APP_RETRIES = 3
_RETRY_BACKOFF_BASE = 1.0  # seconds, doubles each retry


class DeepSeekV4FlashLLM:
    """DeepSeek-compatible client for the downstream extraction path."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        self.api_key = api_key or DEEPSEEK_API_KEY or os.getenv("DEEPSEEK_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")
        self.base_url = (base_url or DEEPSEEK_API_BASE).rstrip("/")
        self.model = model or DEEPSEEK_MODEL
        self.timeout = int(timeout or os.getenv("DEEPSEEK_EXTRACT_TIMEOUT", "300"))

        if not self.api_key:
            raise ValueError("DEEPSEEK_API_KEY environment variable is not set")

        self.http_client = httpx.Client(trust_env=False, timeout=self.timeout)
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
            http_client=self.http_client,
            max_retries=3,
        )

    def _request(self, messages: List[Dict[str, Any]], model: Optional[str] = None, temperature: float = 0.0, response_format: Optional[Dict[str, Any]] = None):
        kwargs: Dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if response_format:
            kwargs["response_format"] = response_format
        return self.client.chat.completions.create(**kwargs)

    def _request_with_retry(self, messages: List[Dict[str, Any]], model: Optional[str] = None, temperature: float = 0.0, response_format: Optional[Dict[str, Any]] = None):
        """Application-level retry wrapper over the SDK call."""
        last_exc = None
        for attempt in range(1, _MAX_APP_RETRIES + 1):
            try:
                return self._request(messages, model=model, temperature=temperature, response_format=response_format)
            except Exception as exc:
                last_exc = exc
                if attempt < _MAX_APP_RETRIES:
                    wait = _RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
                    logger.warning("LLM request failed (attempt %d/%d), retrying in %.1fs: %s", attempt, _MAX_APP_RETRIES, wait, exc)
                    time.sleep(wait)
                else:
                    logger.error("LLM request failed after %d attempts: %s", _MAX_APP_RETRIES, exc)
        raise last_exc

    def chat(self, messages: List[Dict[str, Any]], model: Optional[str] = None, temperature: float = 0.0) -> str:
        try:
            response = self._request_with_retry(messages, model=model, temperature=temperature, response_format={"type": "json_object"})
        except Exception as exc:
            if "response_format" in str(exc):
                response = self._request_with_retry(messages, model=model, temperature=temperature)
            else:
                raise

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError("DeepSeek returned no choices")

        message = choices[0].message
        content = getattr(message, "content", None)
        if content is None:
            raise ValueError("DeepSeek response missing message content")
        return str(content)

    def chat_json(self, messages: List[Dict[str, Any]], model: Optional[str] = None, temperature: float = 0.0) -> Dict[str, Any]:
        retry_messages = list(messages)
        last_exc: Exception | None = None
        for attempt in range(2):
            content = self.chat(retry_messages, model=model, temperature=temperature).strip()
            content = content.replace("```json", "").replace("```", "").strip()
            candidates = [content]
            object_start, object_end = content.find("{"), content.rfind("}")
            array_start, array_end = content.find("["), content.rfind("]")
            if 0 <= object_start < object_end:
                candidates.append(content[object_start : object_end + 1])
            if 0 <= array_start < array_end:
                candidates.append(content[array_start : array_end + 1])
            for candidate in candidates:
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError as exc:
                    last_exc = exc
            retry_messages = [
                *messages,
                {"role": "user", "content": "The previous response was not valid JSON. Return valid JSON only, with no prose."},
            ]
            logger.warning("LLM returned invalid JSON on attempt %d; retrying JSON-only repair.", attempt + 1)
        if last_exc:
            raise last_exc
        raise ValueError("DeepSeek returned invalid JSON")

    def vision_chat(
        self,
        text_prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        model: Optional[str] = None,
        temperature: float = 0.0,
    ) -> str:
        image_data = base64.b64encode(image_bytes).decode("ascii")
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text_prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{image_data}",
                        },
                    },
                ],
            }
        ]
        return self.chat(messages, model=model or self.model, temperature=temperature)

