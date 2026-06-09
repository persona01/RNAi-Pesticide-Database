from __future__ import annotations

import re

_LIST_MARKER_ONLY_RE = re.compile(r"^\s*(?:\(\d+\)|\d+\)|\d+\.)\s*$")
_LIST_MARKER_PREFIX_RE = re.compile(r"^\s*(?:\(\d+\)|\d+\)|\d+\.)\s*")
_DOCUMENT_LABEL_RE = re.compile(r"^\s*(?:table|figure|fig\.?|supplementary\s+table)\s*\d+\s*$", re.IGNORECASE)
_HIGH_RISK_SHORT_TERMS = {
    "v",
    "s",
    "q",
    "o",
    "f",
    "12",
    "AK",
    "PI",
    "CP",
    "PK",
    "Sh",
    "hb",
    "sk",
    "vg",
}


def is_numbered_list_artifact(text: str) -> bool:
    """Return True when a gene-like string looks like a list marker artifact."""
    value = str(text or "").strip()
    if not value:
        return False

    if _LIST_MARKER_ONLY_RE.fullmatch(value):
        return True
    if _LIST_MARKER_PREFIX_RE.match(value):
        return True
    if re.fullmatch(r"\s*\d+\s*\)\s*", value):
        return True
    if re.fullmatch(r"\s*\(\d+\)\s*", value):
        return True
    return False


def is_multi_gene_merge(text: str) -> bool:
    """Return True when a record looks like multiple genes merged into one string."""
    value = str(text or "").strip()
    if not value:
        return False

    lowered = value.lower()
    if "+" in value or " and " in lowered or " or " in lowered:
        return True
    if " / " in value or ", " in value or ";" in value:
        return True

    if "/" not in value:
        return False

    parts = [part.strip() for part in value.split("/") if part.strip()]
    if len(parts) < 2:
        return False

    # Bare slash separators are treated as merges when at least two pieces
    # look like standalone gene tokens or short symbol fragments.
    gene_like_parts = 0
    for part in parts:
        compact = re.sub(r"[^A-Za-z0-9]+", "", part)
        if len(compact) >= 2 and re.search(r"[A-Za-z]", compact):
            gene_like_parts += 1
    return gene_like_parts >= 2


def is_high_risk_short_term(text: str) -> bool:
    """Return True when text matches a deliberately excluded short gene token."""
    value = str(text or "").strip()
    return value in _HIGH_RISK_SHORT_TERMS


def contains_high_risk_short_term(text: str) -> bool:
    """Return True when a record contains one of the deliberately excluded short tokens."""
    value = str(text or "").strip()
    if not value:
        return False
    if is_high_risk_short_term(value):
        return True
    for match in re.finditer(r"\(([^)]{1,20})\)", value):
        inner = match.group(1).strip()
        if is_high_risk_short_term(inner):
            return True
    return False


def should_exclude_gene_record(text: str) -> bool:
    """Return True when a record should be dropped from GeneIndex."""
    return (
        is_numbered_list_artifact(text)
        or bool(_DOCUMENT_LABEL_RE.fullmatch(str(text or "")))
        or is_multi_gene_merge(text)
        or contains_high_risk_short_term(text)
    )
