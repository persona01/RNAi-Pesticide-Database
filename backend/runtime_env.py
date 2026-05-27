"""Helpers for loading backend runtime environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_TRUTHY = {"1", "true", "yes", "on"}


def load_backend_env() -> None:
    """Load the canonical backend env file if it exists.

    The project standardizes on `backend/.env` for local secrets such as
    `DEEPSEEK_API_KEY`. Existing process environment variables still take
    precedence because we load with `override=False`.
    """
    backend_dir = Path(__file__).resolve().parent
    env_file = backend_dir / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)


def is_production_runtime() -> bool:
    app_env = os.getenv("APP_ENV", os.getenv("FLASK_ENV", "development")).strip().lower()
    if app_env in {"prod", "production"}:
        return True
    return os.getenv("REQUIRE_RUNTIME_SECRETS", "").strip().lower() in _TRUTHY


def validate_required_env(*, require_production_secrets: bool | None = None) -> None:
    require_secrets = is_production_runtime() if require_production_secrets is None else require_production_secrets
    required = [
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    if require_secrets:
        required.extend(["DEEPSEEK_API_KEY", "DEEPSEEK_MODEL"])

    missing = [name for name in required if not (os.getenv(name, "").strip())]
    if missing:
        raise RuntimeError(
            "Missing required backend environment variables: " + ", ".join(sorted(missing))
        )
