"""Human-readable record labels; internal content identities stay unchanged."""
from copy import deepcopy
from pathlib import PurePath


def label_public_records(result, *, refresh=False):
    value = deepcopy(dict(result))
    document = value.get("document") or {}
    title = str(document.get("title") or "").strip()
    if not title:
        title = PurePath(str(document.get("source_file") or "Untitled paper").replace("\\", "/")).stem
    numbers = {}
    for row in value.get("display_records", []):
        identity = row.get("evidence_variant_id") or row.get("projection_id")
        if identity not in numbers:
            numbers[identity] = len(numbers) + 1
        number = row.get("record_number") or numbers[identity]
        row["record_number"] = number
        if refresh or not row.get("display_label"):
            row["display_label"] = f"{title} · {number:03d}"
    return value
