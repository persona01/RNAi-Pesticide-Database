"""Model call for the new extraction path.

One request carries the whole paper: page text plus page images. The client is
built here so the new path stays independent of the legacy Reader client.
"""

from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass, field

from openai import OpenAI

DEFAULT_MODEL = os.getenv("PAPER_EXTRACTION_MODEL", os.getenv("DEEPSEEK_MODEL", "deepseek-flash"))
DEFAULT_TIMEOUT = float(os.getenv("PAPER_EXTRACTION_TIMEOUT", "600"))
# This endpoint spends part of the output budget on reasoning tokens; thinking is
# off by default so the budget goes to the JSON body.
DEFAULT_MAX_TOKENS = int(os.getenv("PAPER_EXTRACTION_MAX_TOKENS", "32768"))
THINKING_MODE = os.getenv("PAPER_EXTRACTION_THINKING", "disabled").strip().lower()
API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")
API_KEY_ENV = ("PAPER_EXTRACTION_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY")


class ModelError(RuntimeError):
    """The model reply could not be used: missing key, timeout, truncation, bad JSON."""

    def __init__(self, message: str, *, kind: str = "error", detail: dict | None = None):
        super().__init__(message)
        self.kind = kind
        self.detail = dict(detail or {})


@dataclass
class ModelReply:
    parsed: dict
    raw: str = ""
    usage: dict = field(default_factory=dict)
    finish_reason: str = ""
    elapsed_ms: float = 0.0


def api_key() -> str:
    for name in API_KEY_ENV:
        value = os.getenv(name, "").strip()
        if value:
            return value
    raise ModelError("no API key configured", kind="no_api_key")


def page_content_blocks(document) -> list[dict]:
    """Render body pages as text blocks followed by their images, in page order."""
    blocks: list[dict] = []
    body = {page.number: page for page in document.body_pages}
    for number in document.pages_for_images:
        page = body.get(number)
        text = page.text if page is not None else ""
        if text.strip():
            blocks.append({"type": "text", "text": f"--- Page {number} ---\n{text}"})
        else:
            blocks.append({"type": "text", "text": f"--- Page {number} --- (no body text)"})
        source = next((p for p in document.pages if p.number == number), None)
        if source is not None and source.image_png:
            encoded = base64.b64encode(source.image_png).decode("ascii")
            blocks.append({"type": "text", "text": f"[image of page {number}]"})
            blocks.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{encoded}"},
            })
    return blocks


def build_messages(document, system_prompt: str, instruction: str) -> list[dict]:
    content = [{"type": "text", "text": instruction}]
    content.extend(page_content_blocks(document))
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": content},
    ]


def call_json(messages: list[dict], *, model: str | None = None,
              timeout: float | None = None,
              max_tokens: int | None = None) -> ModelReply:
    """Send one request and return the parsed JSON object."""
    client = OpenAI(api_key=api_key(), base_url=API_BASE.rstrip("/"),
                    timeout=timeout or DEFAULT_TIMEOUT, max_retries=0)
    started = time.perf_counter()
    extra_body = ({"thinking": {"type": "disabled"}}
                  if THINKING_MODE == "disabled" else {})
    response = client.chat.completions.create(
        model=model or DEFAULT_MODEL,
        messages=messages,
        temperature=0.0,
        max_tokens=max_tokens or DEFAULT_MAX_TOKENS,
        response_format={"type": "json_object"},
        **({"extra_body": extra_body} if extra_body else {}),
    )
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    choice = response.choices[0] if response.choices else None
    if choice is None:
        raise ModelError("model returned no choices", kind="empty_reply")
    raw = choice.message.content or ""
    usage = response.usage.model_dump() if response.usage else {}
    if choice.finish_reason == "length":
        raise ModelError("model output was truncated", kind="truncated",
                         detail={"usage": usage, "finish_reason": choice.finish_reason})
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise ModelError(f"model reply is not valid JSON: {exc}", kind="bad_json",
                         detail={"usage": usage, "raw_prefix": raw[:400]}) from exc
    if not isinstance(parsed, dict):
        raise ModelError("model reply is not a JSON object", kind="bad_shape",
                         detail={"usage": usage})
    return ModelReply(parsed=parsed, raw=raw, usage=usage,
                      finish_reason=choice.finish_reason or "", elapsed_ms=elapsed)
