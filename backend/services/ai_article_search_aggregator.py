from typing import Any, Dict, Iterable, List

RNAI_EVIDENCE_TERMS = (
    "rnai",
    "rna interference",
    "dsrna",
    "sirna",
    "sigs",
    "higs",
    "migs",
    "vigs",
    "silencing",
    "knockdown",
    "target gene",
    "target pest",
    "mortality",
    "phenotype",
    "lc50",
    "dosage",
    "concentration",
    "delivery",
    "feeding",
    "spray",
    "transgenic",
    "vector",
)

SECTION_TERMS = (
    "abstract",
    "introduction",
    "materials and methods",
    "methods",
    "results",
    "discussion",
    "conclusion",
)

FIGURE_TABLE_TERMS = (
    "table",
    "figure",
    "fig.",
    "supplementary",
    "supplemental",
)

CATEGORY_TERMS = {
    "sigs": ("spray", "topical", "nanoparticle", "delivery material", "feeding material", "foliar"),
    "higs": ("host-induced", "transgenic", "transformation", "expression system", "plant-mediated"),
    "migs": ("microbe", "bacteria", "yeast", "microbe-induced", "engineered microbe"),
    "vigs": ("virus", "viral vector", "virus-induced"),
}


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


def score_page_evidence(page: Dict[str, Any], category: str | None = None) -> int:
    content = str(page.get("content") or "").lower()
    text_content = str(page.get("text_content") or "").lower()
    ocr_content = str(page.get("ocr_content") or "").lower()
    haystack = "\n".join([content, text_content, ocr_content])
    score = 0

    score += sum(2 for term in RNAI_EVIDENCE_TERMS if term in haystack)
    score += sum(1 for term in SECTION_TERMS if term in haystack)
    score += sum(2 for term in FIGURE_TABLE_TERMS if term in haystack)

    category_key = (category or "").lower()
    score += sum(2 for term in CATEGORY_TERMS.get(category_key, ()) if term in haystack)

    if page.get("page_num") == 1:
        score += 1
    if int(page.get("large_image_count") or 0) > 0:
        score += 2
    elif int(page.get("image_count") or 0) > 0:
        score += 1
    if ocr_content:
        score += 1

    page["evidence_score"] = score
    return score


def _contiguous_windows(pages: List[Dict[str, Any]], max_pages: int) -> List[List[Dict[str, Any]]]:
    max_pages = max(int(max_pages), 1)
    return [pages[start : start + max_pages] for start in range(0, len(pages), max_pages)]


def build_evidence_windows(
    pages: List[Dict[str, Any]],
    category: str | None = None,
    max_window_pages: int = 6,
    context_pages: int = 1,
    low_evidence_window_pages: int = 8,
) -> List[List[Dict[str, Any]]]:
    if not pages:
        return []

    max_window_pages = max(int(max_window_pages), 1)
    context_pages = max(int(context_pages), 0)
    low_evidence_window_pages = max(int(low_evidence_window_pages), max_window_pages)
    old_window_count = max(len(build_page_chunks(pages, chunk_size=4, overlap=1)), 1)

    scores = [score_page_evidence(page, category=category) for page in pages]
    high_indices = [index for index, score in enumerate(scores) if score >= 3]

    if not high_indices:
        return _contiguous_windows(pages, low_evidence_window_pages)[:old_window_count]

    ranges: List[tuple[int, int]] = []
    for index in high_indices:
        start = max(0, index - context_pages)
        end = min(len(pages) - 1, index + context_pages)
        if ranges and start <= ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
        else:
            ranges.append((start, end))

    windows: List[List[Dict[str, Any]]] = []
    for start, end in ranges:
        current = start
        while current <= end:
            chunk_end = min(end, current + max_window_pages - 1)
            windows.append(pages[current : chunk_end + 1])
            current = chunk_end + 1

    if len(windows) <= old_window_count:
        return windows

    ranked = sorted(
        enumerate(windows),
        key=lambda item: max(int(page.get("evidence_score") or 0) for page in item[1]),
        reverse=True,
    )[:old_window_count]
    return [window for _, window in sorted(ranked, key=lambda item: item[0])]


def select_classification_pages(pages: List[Dict[str, Any]], max_pages: int = 8) -> List[Dict[str, Any]]:
    if not pages:
        return []

    max_pages = max(int(max_pages), 1)
    for page in pages:
        score_page_evidence(page)

    selected: Dict[int, Dict[str, Any]] = {}
    selected[0] = pages[0]

    conclusion_terms = ("conclusion", "discussion", "summary")
    abstract_terms = ("abstract",)
    for terms in (abstract_terms, conclusion_terms):
        for index, page in enumerate(pages):
            content = str(page.get("content") or "").lower()
            if any(term in content for term in terms):
                selected.setdefault(index, page)
                break

    ranked = sorted(
        enumerate(pages),
        key=lambda item: (int(item[1].get("evidence_score") or 0), -item[0]),
        reverse=True,
    )
    for index, page in ranked:
        if len(selected) >= max_pages:
            break
        selected.setdefault(index, page)

    return [selected[index] for index in sorted(selected)]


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

