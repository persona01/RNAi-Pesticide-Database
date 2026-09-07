from __future__ import annotations

import os
from collections.abc import MutableSequence

from runtime_env import is_production_runtime

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}
DEFAULT_VISIBLE_ROW_CAP = 50


def _env_bool(name: str) -> bool | None:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return None
    if raw in _TRUTHY:
        return True
    if raw in _FALSY:
        return False
    return None


def data_exposure_lock_enabled() -> bool:
    configured = _env_bool("DATA_EXPOSURE_LOCK_ENABLED")
    if configured is not None:
        return configured
    return is_production_runtime()


def assistant_anti_exfil_enabled() -> bool:
    configured = _env_bool("ASSISTANT_ANTI_EXFIL_ENABLED")
    if configured is not None:
        return configured
    return data_exposure_lock_enabled()


def visible_row_cap() -> int:
    raw = os.getenv("DATA_EXPOSURE_ROW_CAP", "").strip()
    if not raw:
        return DEFAULT_VISIBLE_ROW_CAP
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_VISIBLE_ROW_CAP


def visible_row_filter(table: str, *, row_column: str = "row_id") -> tuple[str, tuple[int, ...]]:
    """Compatibility shim: exposure policy never narrows the database fact domain."""

    del table, row_column
    return "", ()


def append_visible_row_filter(
    where_parts: MutableSequence[str],
    params: MutableSequence,
    table: str,
    *,
    row_column: str = "row_id",
) -> None:
    """Do not add exposure limits to SQL predicates.

    Callers must enforce structured output limits after querying the complete
    fact domain.
    """

    del where_parts, params, table, row_column


def clamp_page_size(per_page: int) -> int:
    if not data_exposure_lock_enabled():
        return per_page
    if per_page <= 0:
        return visible_row_cap()
    return max(1, min(per_page, visible_row_cap()))


def cache_scope_suffix() -> str:
    return "full"


def safe_error_message(exc: Exception, fallback: str = "Internal server error.") -> str:
    if data_exposure_lock_enabled() or is_production_runtime():
        return fallback
    return str(exc)
