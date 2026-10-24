"""Resolve the client address that rate limiting and anti-scraping rely on.

``X-Forwarded-For`` is append-only: a proxy appends the peer address it saw to
whatever the client already sent. Reading the *first* element therefore lets a
client choose its own identity. The trustworthy entry is the one added by the
last trusted hop, counted from the right.
"""

from __future__ import annotations

import os

TRUSTED_PROXY_HOPS_ENV = "TRUSTED_PROXY_HOPS"
DEFAULT_TRUSTED_PROXY_HOPS = 1


def trusted_proxy_hops() -> int:
    raw = os.getenv(TRUSTED_PROXY_HOPS_ENV, "").strip()
    if not raw:
        return DEFAULT_TRUSTED_PROXY_HOPS
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_TRUSTED_PROXY_HOPS


def client_ip(request) -> str:
    """Return the peer address, ignoring client-supplied forwarding claims."""
    hops = trusted_proxy_hops()
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
    if parts:
        # Keep only the addresses appended by trusted proxies: the rightmost
        # `hops` entries, and take the oldest of those (the actual client).
        trusted = parts[-hops:]
        return trusted[0]
    real_ip = (request.headers.get("X-Real-IP") or "").strip()
    if real_ip:
        return real_ip
    return request.remote_addr or "unknown"
