from __future__ import annotations

import re


_WORD_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+")
_SPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[\s\-_./\\()（）,:;，。！？【】\[\]{}<>\"'`~|]+")


def normalize_text(text: str | None) -> str:
    value = str(text or "").strip().lower()
    value = value.replace("’", "'")
    value = value.replace("–", "-").replace("—", "-")
    value = _PUNCT_RE.sub(" ", value)
    return _SPACE_RE.sub(" ", value).strip()


def tokenize(text: str | None) -> list[str]:
    normalized = normalize_text(text)
    if not normalized:
        return []
    return _WORD_RE.findall(normalized)


_CJK_RE = re.compile(r'[一-鿿]')


def _word_boundary_in(alias_norm: str, query_norm: str) -> bool:
    """Check if alias_norm appears in query_norm as a whole word/phrase."""
    if not alias_norm or not query_norm:
        return False
    if _CJK_RE.search(alias_norm):
        return alias_norm in query_norm
    return bool(re.search(r'\b' + re.escape(alias_norm) + r'\b', query_norm))


def unique_sorted(values):
    seen = set()
    ordered = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered
