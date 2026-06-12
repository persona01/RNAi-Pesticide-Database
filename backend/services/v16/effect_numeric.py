from __future__ import annotations

import re
from typing import Any


PATTERNS = (
    ("percent_reduction", "percent", "decrease", r"(?:reduced|decreased|downregulated)\s+by\s+(\d+(?:\.\d+)?)\s*%"),
    ("percent_increase", "percent", "increase", r"(?:increased|elevated)\s+by\s+(\d+(?:\.\d+)?)\s*%"),
    ("fold_decrease", "fold_change", "decrease", r"(?:downregulated|reduced)\s+by\s+(\d+(?:\.\d+)?)\s*[- ]?fold"),
    ("control_percent", "relative_to_control", "decrease", r"reduced\s+to\s+(\d+(?:\.\d+)?)\s*%\s+of\s+control"),
    ("mortality_percent", "mortality", "increase", r"mortality(?:\s+\w+){0,3}\s+(\d+(?:\.\d+)?)\s*%"),
    ("knockdown_percent", "knockdown", "decrease", r"knockdown(?:\s+\w+){0,3}\s+(\d+(?:\.\d+)?)\s*%"),
    ("relative_mrna_percent", "relative_mrna", "unknown", r"(?:relative\s+)?mRNA(?:\s+\w+){0,3}\s+(\d+(?:\.\d+)?)\s*%"),
    ("lc50", "LC50", "unknown", r"LC50\s*[:=]?\s*(\d+(?:\.\d+)?)\s*([A-Za-zµμ]+(?:/[A-Za-z]+)?)?"),
    ("ld50", "LD50", "unknown", r"LD50\s*[:=]?\s*(\d+(?:\.\d+)?)\s*([A-Za-zµμ]+(?:/[A-Za-z]+)?)?"),
    ("lc90", "LC90", "unknown", r"LC90\s*[:=]?\s*(\d+(?:\.\d+)?)\s*([A-Za-zµμ]+(?:/[A-Za-z]+)?)?"),
)


def parse_effect(raw_text: str) -> dict[str, Any] | None:
    text = str(raw_text or "")
    for pattern_name, metric, direction, pattern in PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        unit = "%"
        if metric == "fold_change":
            unit = "fold"
        elif metric in {"LC50", "LD50", "LC90"}:
            unit = match.group(2) or "unspecified"
        return {
            "metric": metric,
            "value": float(match.group(1)),
            "unit": unit,
            "direction": direction,
            "raw_text": text,
            "matched_span": match.group(0),
            "parse_pattern": pattern_name,
            "confidence": 0.9,
        }
    return None
