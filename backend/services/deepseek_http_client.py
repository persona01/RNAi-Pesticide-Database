"""HTTP transport for DeepSeek-compatible chat completion calls."""

from __future__ import annotations

import threading
from typing import Any

import requests
from requests.adapters import HTTPAdapter

_POOL_CONNECTIONS = 10
_POOL_MAXSIZE = 20

_thread_local = threading.local()


def _create_session() -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(
        pool_connections=_POOL_CONNECTIONS,
        pool_maxsize=_POOL_MAXSIZE,
        max_retries=0,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = _create_session()
        _thread_local.session = session
    return session


def post_chat_completions(
    base_url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout: int | float | None,
) -> requests.Response:
    """Post to the DeepSeek-compatible chat completions endpoint."""
    return _get_session().post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
