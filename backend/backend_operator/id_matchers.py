from __future__ import annotations

import re
from typing import Any

_NUMERIC_ID_RE = re.compile(r"(\d+)")


def extract_numeric_id(value: Any) -> int | None:
    """
    Extract the first numeric token from an ID-like value.

    Examples:
      - RNAI_OTHERS_00551 -> 551
      - RP_ID: Others-551 -> 551
    """
    if value is None:
        return None

    match = _NUMERIC_ID_RE.search(str(value))
    if not match:
        return None

    return int(match.group(1))


def build_numeric_id_index(rows, id_column: str = "ID") -> dict[int, list[int]]:
    """
    Build an index from normalized numeric ID to row_id values.
    """
    index: dict[int, list[int]] = {}
    for row in rows:
        row_id = row["row_id"] if isinstance(row, dict) else row[0]
        raw_id = row[id_column] if isinstance(row, dict) else row[1]
        numeric_id = extract_numeric_id(raw_id)
        if numeric_id is None:
            continue
        index.setdefault(numeric_id, []).append(int(row_id))
    return index
