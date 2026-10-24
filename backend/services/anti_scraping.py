from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import time
from urllib.parse import urlparse
from collections import deque
from dataclasses import dataclass, field

from flask import jsonify, request

from runtime_env import is_production_runtime
from services.bounded_cache import BoundedTTLCache
from services.client_identity import client_ip
from services.data_exposure_policy import data_exposure_lock_enabled
from services.request_limiter import RATE_LIMITER

LOGGER = logging.getLogger(__name__)
SESSION_COOKIE = "rnai_access_session"
SENSITIVE_PATH_RE = re.compile(
    r"(^|/)(?:\.git|\.env|__pycache__|backend|test|tests|docs|logs|uploads)(?:/|$)|"
    r"\.(?:py|pyc|pyo|db|sqlite|sql|env|log|bak)$",
    re.IGNORECASE,
)
EXPORT_INTENT_RE = re.compile(
    r"\b(download|export|csv|xlsx|json|all\s+(?:records|rows|data)|full\s+(?:table|record|dataset)|"
    r"complete\s+(?:table|record|dataset)|list\s+all|show\s+all|dump|enumerate)\b",
    re.IGNORECASE,
)



def normalize_cors_origins(raw_origins: str | list[str] | tuple[str, ...]) -> list[str]:
    if isinstance(raw_origins, str):
        origins = [origin.strip() for origin in raw_origins.split(",")]
    else:
        origins = [str(origin).strip() for origin in raw_origins]

    normalized = []
    for origin in origins:
        if not origin:
            continue
        if origin == "*":
            normalized.append(origin)
            continue
        if "://" not in origin:
            origin = f"https://{origin}" if is_production_runtime() else f"http://{origin}"
        normalized.append(origin.rstrip("/"))
    return normalized


@dataclass
class ActorSignals:
    row_probe_events: deque[tuple[float, str]] = field(default_factory=deque)
    search_events: deque[tuple[float, str]] = field(default_factory=deque)
    blocked_until: float = 0.0
    strikes: int = 0


def _configured_signal_limit() -> int:
    raw = os.getenv("ANTI_SCRAPING_MAX_ACTORS", "").strip()
    if not raw:
        return 20_000
    try:
        return max(1, int(raw))
    except ValueError:
        return 20_000


_SIGNALS = BoundedTTLCache(max_entries=_configured_signal_limit(), ttl_seconds=1_800)


def _signals_for(actor: str) -> ActorSignals:
    return _SIGNALS.get_or_create(actor, ActorSignals)


def register_anti_scraping(app) -> None:
    @app.before_request
    def _anti_scraping_before_request():
        if _is_sensitive_path(request.path):
            return _reject(404, "NOT_FOUND")

        if not data_exposure_lock_enabled():
            return None

        actor = _actor_key()
        signals = _signals_for(actor)
        now = time.time()
        if signals.blocked_until > now:
            return _reject(429, "TEMPORARILY_RATE_LIMITED", retry_after=int(signals.blocked_until - now))

        category = _request_category()
        limit, window = _rate_policy(category)
        if _is_low_trust_request():
            limit = max(5, limit // 2)
        ok, retry_after = RATE_LIMITER.check(f"anti:{category}:{actor}", limit=limit, window_seconds=window)
        if not ok:
            _strike(actor, "rate_limit", category)
            return _reject(429, "RATE_LIMITED", retry_after=retry_after)

        probe_error = _detect_row_probe(actor, signals, now)
        if probe_error:
            return probe_error

        search_error = _detect_search_enumeration(actor, signals, now)
        if search_error:
            return search_error

        if category == "ai" and _looks_like_export_intent():
            _strike(actor, "assistant_export_intent", category)
            if signals.strikes >= 3:
                signals.blocked_until = now + 600
                return _reject(429, "TEMPORARILY_RATE_LIMITED", retry_after=600)

        return None

    @app.after_request
    def _anti_scraping_after_request(response):
        if data_exposure_lock_enabled() and not request.cookies.get(SESSION_COOKIE):
            response.set_cookie(
                SESSION_COOKIE,
                secrets.token_urlsafe(18),
                httponly=True,
                secure=is_production_runtime(),
                samesite="Lax",
                max_age=86400,
            )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response


def validate_production_cors(allowed_origins: list[str]) -> None:
    if is_production_runtime() and not allowed_origins:
        raise RuntimeError("CORS_ALLOWED_ORIGINS must be set in production.")
    if is_production_runtime() and "*" in allowed_origins:
        raise RuntimeError("CORS_ALLOWED_ORIGINS cannot be '*' in production.")
    invalid = []
    for origin in allowed_origins:
        parsed = urlparse(origin)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
            invalid.append(origin)
    if invalid:
        raise RuntimeError("Invalid CORS_ALLOWED_ORIGINS values: " + ", ".join(invalid))


def assistant_export_intent(text: str) -> bool:
    return bool(EXPORT_INTENT_RE.search(str(text or "")))


def _is_sensitive_path(path: str) -> bool:
    return bool(SENSITIVE_PATH_RE.search(path or ""))


def _client_ip() -> str:
    return client_ip(request)


def _actor_key() -> str:
    raw = "|".join([
        _client_ip(),
        request.cookies.get(SESSION_COOKIE, ""),
        request.headers.get("User-Agent", ""),
    ])
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()[:32]


def _request_category() -> str:
    path = request.path or ""
    if path.startswith("/api/ai/"):
        return "ai"
    if path.startswith("/api/download/"):
        return "download"
    if path.endswith("/blastn"):
        return "blast"
    if path.startswith("/api/search") or path.startswith("/api/fuzzy-search"):
        return "search"
    if "/stats/" in path or path.endswith("/facets") or path.endswith("/heatmap_light"):
        return "aggregate"
    if re.search(r"/api/[^/]+/\d+$", path):
        return "detail"
    if path.startswith("/api/"):
        return "data"
    return "static"


def _rate_policy(category: str) -> tuple[int, int]:
    return {
        "ai": (20, 60),
        "blast": (12, 60),
        "download": (5, 60),
        "search": (45, 60),
        "aggregate": (60, 60),
        "detail": (80, 60),
        "data": (90, 60),
        "static": (180, 60),
    }.get(category, (60, 60))


def _is_low_trust_request() -> bool:
    if request.method == "OPTIONS":
        return False
    ua = request.headers.get("User-Agent", "").strip().lower()
    if not ua or any(token in ua for token in ("curl", "wget", "python-requests", "scrapy", "httpclient")):
        return True
    if request.path.startswith("/api/") and not (request.headers.get("Origin") or request.headers.get("Referer")):
        return True
    return False


def _detect_row_probe(actor: str, signals: ActorSignals, now: float):
    match = re.search(r"/api/([^/]+)/(\d+)$", request.path or "")
    if not match:
        return None
    _prune(signals.row_probe_events, now - 300)
    signals.row_probe_events.append((now, f"{match.group(1)}:{match.group(2)}"))
    distinct = {item for _, item in signals.row_probe_events}
    if len(distinct) > 35:
        _strike(actor, "row_id_probe", "detail")
        signals.blocked_until = now + 600
        return _reject(429, "ROW_ID_PROBE_LIMITED", retry_after=600)
    return None


def _detect_search_enumeration(actor: str, signals: ActorSignals, now: float):
    if _request_category() not in {"search", "data"}:
        return None
    query = (request.args.get("q") or "").strip()
    if not query:
        return None
    _prune(signals.search_events, now - 300)
    signals.search_events.append((now, query.casefold()))
    distinct = {item for _, item in signals.search_events}
    if len(distinct) > 40:
        _strike(actor, "search_enumeration", "search")
        signals.blocked_until = now + 600
        return _reject(429, "SEARCH_ENUMERATION_LIMITED", retry_after=600)
    return None


def _looks_like_export_intent() -> bool:
    text = ""
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        messages = payload.get("messages") or []
        if messages:
            text = str((messages[-1] or {}).get("content") or "")
    return assistant_export_intent(text)


def _strike(actor: str, reason: str, category: str) -> None:
    signals = _signals_for(actor)
    signals.strikes += 1
    LOGGER.warning("anti_scraping_strike actor=%s category=%s reason=%s strikes=%s", actor, category, reason, signals.strikes)


def _reject(status: int, code: str, *, retry_after: int | None = None):
    response = jsonify({"error": code})
    response.status_code = status
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response


def _prune(events: deque, cutoff: float) -> None:
    while events and events[0][0] < cutoff:
        events.popleft()
