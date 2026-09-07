"""Helpers for loading backend runtime environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_TRUTHY = {"1", "true", "yes", "on"}


def _normalize_deepseek_base(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return "https://api.deepseek.com/v1"
    if base.endswith("/v1"):
        return base
    return f"{base}/v1"


def load_backend_env() -> None:
    """Load the canonical backend env file if it exists.

    The project standardizes on `backend/.env` for local secrets such as
    `DEEPSEEK_API_KEY`. Existing process environment variables still take
    precedence because we load with `override=False`.
    """
    backend_dir = Path(__file__).resolve().parent
    env_file = backend_dir / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False, encoding="utf-8-sig")


def get_llm_runtime_settings() -> dict[str, str | bool]:
    """Return current LLM settings without relying on cached config constants."""
    load_backend_env()
    api_key = os.getenv("DEEPSEEK_API_KEY", os.getenv("OPENAI_API_KEY", "")).strip()
    return {
        "api_key": api_key,
        "api_key_present": bool(api_key),
        "base_url": _normalize_deepseek_base(os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")),
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash").strip() or "deepseek-v4-flash",
    }


def get_plan_graph_max_workers(default: int = 2) -> int:
    raw = os.getenv("PLAN_GRAPH_MAX_WORKERS", "").strip()
    if not raw:
        return max(1, int(default))
    try:
        return max(1, int(raw))
    except ValueError:
        return max(1, int(default))


def is_production_runtime() -> bool:
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).strip().lower()
    if app_env in {"prod", "production"}:
        return True
    return os.getenv("REQUIRE_RUNTIME_SECRETS", "").strip().lower() in _TRUTHY


def validate_required_env(*, require_production_secrets: bool | None = None) -> None:
    require_secrets = is_production_runtime() if require_production_secrets is None else require_production_secrets
    required = []
    if not os.getenv("POSTGRES_DSN", "").strip():
        required.extend([
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
        ])
    if require_secrets:
        required.extend(["DEEPSEEK_API_KEY", "DEEPSEEK_MODEL"])

    missing = [name for name in required if not (os.getenv(name, "").strip())]
    if missing:
        raise RuntimeError(
            "Missing required backend environment variables: " + ", ".join(sorted(missing))
        )
