"""Shared text processing utilities for AI services."""

from .ai_indexes._common import normalize_text


def compact_text(text: str | None) -> str:
    """Normalize text and remove all whitespace. Used for fuzzy matching."""
    return normalize_text(text).replace(" ", "")