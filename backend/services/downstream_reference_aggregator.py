from typing import Any, Dict, Iterable, List


def build_page_chunks(pages: List[Dict[str, Any]], chunk_size: int = 4, overlap: int = 1) -> List[List[Dict[str, Any]]]:
    if not pages:
        return []

    chunk_size = max(int(chunk_size), 1)
    overlap = max(min(int(overlap), chunk_size - 1), 0)
    step = max(chunk_size - overlap, 1)
    chunks = []

    for start in range(0, len(pages), step):
        chunk = pages[start : start + chunk_size]
        if chunk:
            chunks.append(chunk)
        if start + chunk_size >= len(pages):
            break

    return chunks


def render_chunk_text(chunk_pages: Iterable[Dict[str, Any]]) -> str:
    return "\n\n".join(
        [
            f"--- Page {page['page_num']} ---\n{page.get('content') or ''}".strip()
            for page in chunk_pages
        ]
    )


def merge_extracted_records(category: str, chunk_payloads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge chunk-level records while preserving the original ordering."""
    merged: List[Dict[str, Any]] = []
    seen = set()

    for chunk_payload in chunk_payloads:
        for record in chunk_payload.get("records", []) or []:
            signature = tuple(sorted((key, str(value)) for key, value in record.items() if value not in (None, "")))
            if signature in seen:
                continue
            seen.add(signature)
            merged.append(record)

    return merged
