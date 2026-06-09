"""SSE client helper for consuming /ai/chat/stream from probe and verification scripts.

Usage:
    from sse_client import stream_ai_chat

    result = stream_ai_chat(messages, session_id="probe-1", base_url="http://localhost:5000")
    print(result["mode"], result.get("content", "")[:200])
"""
import json
import requests


def stream_ai_chat(
    messages: list[dict],
    *,
    session_id: str = "",
    plan_only: bool = False,
    base_url: str = "http://localhost:5000",
    timeout: int = 120,
    headers: dict | None = None,
) -> dict:
    """POST to /ai/chat/stream and consume SSE events until result or [DONE].

    Returns the final result.data dict, or an error dict if no result was received.
    """
    payload = {
        "messages": messages,
        "session_id": session_id,
        "plan_only": plan_only,
    }
    url = f"{base_url.rstrip('/')}/api/ai/chat/stream"

    resp = requests.post(url, json=payload, stream=True, timeout=timeout, headers=headers)
    resp.raise_for_status()

    result_data = None
    error_content = None

    for line in resp.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        payload_str = line[6:].strip()
        if payload_str == "[DONE]":
            break
        try:
            event = json.loads(payload_str)
        except json.JSONDecodeError:
            continue

        if event.get("type") == "result":
            result_data = event.get("data")
        elif event.get("type") == "error":
            error_content = event.get("content", "Unknown error")

    if result_data is not None:
        return result_data

    return {
        "intent": "chat_qa",
        "mode": "error",
        "content": error_content or "Stream ended without a result event.",
        "sources": [],
    }


def stream_ai_chat_events(
    messages: list[dict],
    *,
    session_id: str = "",
    plan_only: bool = False,
    base_url: str = "http://localhost:5000",
    timeout: int = 120,
    headers: dict | None = None,
):
    """Generator that yields raw SSE events from /ai/chat/stream.

    Use when you need access to intermediate events (status, tool, content).
    """
    payload = {
        "messages": messages,
        "session_id": session_id,
        "plan_only": plan_only,
    }
    url = f"{base_url.rstrip('/')}/api/ai/chat/stream"

    resp = requests.post(url, json=payload, stream=True, timeout=timeout, headers=headers)
    resp.raise_for_status()

    for line in resp.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        payload_str = line[6:].strip()
        if payload_str == "[DONE]":
            break
        try:
            event = json.loads(payload_str)
        except json.JSONDecodeError:
            continue
        yield event