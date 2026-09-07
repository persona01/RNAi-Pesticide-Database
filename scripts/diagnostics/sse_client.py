"""SSE client helper for consuming /ai/chat/stream from probe and verification scripts.

Consumes the strict v2 SSE envelope and enforces request/sequence/terminal invariants.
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
    """POST to /ai/chat/stream and return the complete payload."""
    payload = {
        "messages": messages,
        "session_id": session_id,
        "plan_only": plan_only,
    }
    url = f"{base_url.rstrip('/')}/api/ai/chat/stream"

    resp = requests.post(url, json=payload, stream=True, timeout=timeout, headers=headers)
    resp.raise_for_status()

    for event in _iter_v2_events(resp):
        if event["event"] == "complete":
            return event["payload"]
        if event["event"] == "failed":
            payload = event["payload"]
            return {
                "contract_version": "2.0",
                "request_id": event["request_id"],
                "kind": "error",
                "code": payload["code"],
                "message": payload["message"],
                "retryable": payload["retryable"],
            }
    raise RuntimeError("Stream ended without a terminal event")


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

    yield from _iter_v2_events(resp)


def _iter_v2_events(resp):
    expected_sequence = 0
    request_id = None
    terminal_seen = False
    for line in resp.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        payload_str = line[6:].strip()
        try:
            event = json.loads(payload_str)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Invalid SSE JSON: {exc}") from exc
        if event.get("contract_version") != "2.0":
            raise RuntimeError("Unexpected SSE contract version")
        if event.get("sequence") != expected_sequence:
            raise RuntimeError(f"Invalid SSE sequence: expected {expected_sequence}, got {event.get('sequence')}")
        expected_sequence += 1
        request_id = request_id or event.get("request_id")
        if event.get("request_id") != request_id:
            raise RuntimeError("SSE request_id changed during stream")
        if terminal_seen:
            raise RuntimeError("SSE event received after terminal event")
        if event.get("event") in {"complete", "failed"}:
            terminal_seen = True
        yield event
    if not terminal_seen:
        raise RuntimeError("Stream ended without complete or failed")
