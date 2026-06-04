from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path


_WORD_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+")
_SPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[\s\-_./\\()（）,:;，。！？【】\[\]{}<>\"'`~|]+")


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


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


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def stable_hash_vector(text: str | None, dim: int = 384) -> list[float]:
    tokens = tokenize(text)
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    norm_text = normalize_text(text)

    def _bucket(value: str) -> tuple[int, float]:
        digest = hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest()
        number = int.from_bytes(digest, "big", signed=False)
        index = number % dim
        sign = 1.0 if ((number >> 1) & 1) else -1.0
        return index, sign

    for token in tokens:
        index, sign = _bucket(f"tok:{token}")
        vec[index] += sign * (1.0 + min(len(token), 12) / 12.0)

    for i in range(len(norm_text) - 1):
        gram = norm_text[i : i + 2]
        if gram.strip():
            index, sign = _bucket(f"bg:{gram}")
            vec[index] += sign * 0.6

    return vec


def jaccard_score(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def unique_sorted(values):
    seen = set()
    ordered = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered
