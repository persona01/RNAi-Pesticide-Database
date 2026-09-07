"""Full-coverage token windows for AI Reader extraction."""

from __future__ import annotations

import re
from typing import Any, Callable

_EXCLUDED_SECTION_HEADINGS = {
    "acknowledgement": "acknowledgements",
    "acknowledgements": "acknowledgements",
    "acknowledgment": "acknowledgements",
    "acknowledgments": "acknowledgements",
    "references": "references",
    "bibliography": "references",
    "literature cited": "references",
}
_ACKNOWLEDGEMENT_END_HEADINGS = {
    "abstract",
    "introduction",
    "materials and methods",
    "methods",
    "results",
    "discussion",
    "conclusion",
    "conclusions",
    "author contributions",
    "conflict of interest",
    "conflicts of interest",
    "competing interests",
    "declaration of competing interest",
    "data availability",
    "data availability statement",
    "funding",
    "supplementary material",
    "appendix",
}


def _normalized_heading(text: str) -> str:
    return re.sub(r"[\s.:]+", " ", text.strip().casefold()).strip()


def prepare_extraction_pages(
    pages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Remove non-scientific tail sections without discarding preceding page text."""
    kept_pages: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    excluded_reason: str | None = None

    for page in pages:
        content = str(page.get("content") or "")
        events: list[tuple[int, str, str | None]] = []
        for line_match in re.finditer(r"(?m)^[^\r\n]*", content):
            raw_line = line_match.group(0).strip()
            if not raw_line:
                continue
            unnumbered = re.sub(r"^\d+(?:\.\d+)*[.)]?\s+", "", raw_line)
            heading = _normalized_heading(unnumbered)
            reason = _EXCLUDED_SECTION_HEADINGS.get(heading)
            if reason:
                events.append((line_match.start(), "exclude", reason))
            elif heading in _ACKNOWLEDGEMENT_END_HEADINGS:
                events.append((line_match.start(), "boundary", None))

        kept_segments: list[str] = []
        excluded_segments: list[dict[str, Any]] = []

        def append_segment(start: int, end: int, reason: str | None) -> None:
            if end <= start:
                return
            if reason:
                if (
                    excluded_segments
                    and excluded_segments[-1]["reason"] == reason
                    and excluded_segments[-1]["source_char_end"] == start
                ):
                    excluded_segments[-1]["source_char_end"] = end
                    excluded_segments[-1]["excluded_text"] += content[start:end]
                else:
                    excluded_segments.append({
                        "page_num": page.get("page_num"),
                        "reason": reason,
                        "excluded_text": content[start:end],
                        "source_char_start": start,
                        "source_char_end": end,
                    })
            else:
                kept_segments.append(content[start:end])

        cursor = 0
        for position, event_type, event_reason in events:
            append_segment(cursor, position, excluded_reason)
            if event_type == "exclude":
                excluded_reason = event_reason
            elif excluded_reason == "acknowledgements":
                excluded_reason = None
            cursor = position
        append_segment(cursor, len(content), excluded_reason)

        kept_content = "".join(kept_segments).strip()
        if kept_content:
            kept_page = dict(page)
            kept_page["content"] = kept_content
            kept_pages.append(kept_page)
        for segment in excluded_segments:
            segment["excluded_text"] = str(segment["excluded_text"]).strip()
            exclusions.append(segment)

    return kept_pages, exclusions


def _default_token_counter(text: str) -> int:
    """Conservative dependency-free estimate for mixed English/CJK scientific text."""
    if not text:
        return 0
    return max((len(text) + 2) // 3, 1)


def _render_fragments(fragments: list[dict[str, Any]]) -> str:
    rendered: list[str] = []
    previous_page: Any = object()
    for fragment in fragments:
        page_num = fragment["page_num"]
        if page_num != previous_page:
            if rendered:
                rendered.append("\n\n")
            rendered.append(f"--- Page {page_num} ---\n")
            previous_page = page_num
        rendered.append(fragment["content"])
    return "".join(rendered)


def _window_payload(
    fragments: list[dict[str, Any]],
    token_counter: Callable[[str], int],
) -> dict[str, Any]:
    text = _render_fragments(fragments)
    page_numbers = list(dict.fromkeys(fragment["page_num"] for fragment in fragments))
    return {
        "text": text,
        "pages": [
            {
                "page_num": fragment["page_num"],
                "content": fragment["content"],
                "source_char_start": fragment["source_char_start"],
                "source_char_end": fragment["source_char_end"],
            }
            for fragment in fragments
        ],
        "page_numbers": page_numbers,
        "source_spans": [
            {
                "page_num": fragment["page_num"],
                "source_char_start": fragment["source_char_start"],
                "source_char_end": fragment["source_char_end"],
            }
            for fragment in fragments
        ],
        "overlap_source_spans": [],
        "estimated_tokens": token_counter(text),
    }


def _preferred_text_break(content: str, start: int, hard_end: int) -> int:
    """Prefer a nearby paragraph/sentence boundary; retain hard split as fallback."""
    if hard_end >= len(content):
        return hard_end
    candidate_text = content[start:hard_end]
    minimum = max(len(candidate_text) // 2, 1)
    boundaries = [
        match.end()
        for match in re.finditer(
            r"\n[ \t]*\n+|[.!?。！？](?:[ \t]+|\n+|$)",
            candidate_text,
        )
        if match.end() >= minimum
    ]
    return start + boundaries[-1] if boundaries else hard_end


def build_budgeted_windows(
    pages: list[dict[str, Any]],
    max_tokens: int = 12_000,
    overlap_tokens: int = 400,
    token_counter: Callable[[str], int] | None = None,
) -> list[dict[str, Any]]:
    """Build page-aware windows whose rendered payload never exceeds the budget."""
    max_tokens = int(max_tokens)
    overlap_tokens = int(overlap_tokens)
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must satisfy 0 <= overlap_tokens < max_tokens")
    count_tokens = token_counter or _default_token_counter
    novel_budget = max_tokens - overlap_tokens if overlap_tokens else max_tokens
    windows: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []

    def finish_current() -> None:
        nonlocal current
        if current:
            windows.append(_window_payload(current, count_tokens))
            current = []

    for page in pages:
        content = str(page.get("content") or "")
        page_num = page.get("page_num")
        cursor = 0
        while cursor < len(content):
            remainder = {
                "page_num": page_num,
                "content": content[cursor:],
                "source_char_start": cursor,
                "source_char_end": len(content),
            }
            if count_tokens(_render_fragments([*current, remainder])) <= novel_budget:
                current.append(remainder)
                cursor = len(content)
                continue
            if current:
                finish_current()
                continue

            low, high = cursor + 1, len(content)
            best_end: int | None = None
            while low <= high:
                midpoint = (low + high) // 2
                candidate = {
                    "page_num": page_num,
                    "content": content[cursor:midpoint],
                    "source_char_start": cursor,
                    "source_char_end": midpoint,
                }
                if count_tokens(_render_fragments([candidate])) <= novel_budget:
                    best_end = midpoint
                    low = midpoint + 1
                else:
                    high = midpoint - 1
            if best_end is None:
                raise ValueError(
                    "max_tokens minus overlap_tokens is too small to hold "
                    "a page marker and one character"
                )
            best_end = _preferred_text_break(content, cursor, best_end)
            current.append({
                "page_num": page_num,
                "content": content[cursor:best_end],
                "source_char_start": cursor,
                "source_char_end": best_end,
            })
            cursor = best_end
            finish_current()

    finish_current()
    if not overlap_tokens or len(windows) < 2:
        return windows

    overlapped_windows = [windows[0]]
    for previous, base_window in zip(windows, windows[1:]):
        base_fragments = [dict(fragment) for fragment in base_window["pages"]]
        overlap_fragments: list[dict[str, Any]] = []
        for previous_fragment in reversed(previous["pages"]):
            previous_content = str(previous_fragment["content"])

            def overlap_fits(length: int) -> bool:
                if length < 1:
                    return True
                fragment = {
                    "page_num": previous_fragment["page_num"],
                    "content": previous_content[-length:],
                    "source_char_start": previous_fragment["source_char_end"] - length,
                    "source_char_end": previous_fragment["source_char_end"],
                }
                candidate_overlap = [fragment, *overlap_fragments]
                overlap_text = "".join(item["content"] for item in candidate_overlap)
                return (
                    count_tokens(overlap_text) <= overlap_tokens
                    and count_tokens(_render_fragments([*candidate_overlap, *base_fragments]))
                    <= max_tokens
                )

            low, high = 1, len(previous_content)
            best_length = 0
            while low <= high:
                midpoint = (low + high) // 2
                if overlap_fits(midpoint):
                    best_length = midpoint
                    low = midpoint + 1
                else:
                    high = midpoint - 1
            if best_length:
                overlap_fragments.insert(0, {
                    "page_num": previous_fragment["page_num"],
                    "content": previous_content[-best_length:],
                    "source_char_start": previous_fragment["source_char_end"] - best_length,
                    "source_char_end": previous_fragment["source_char_end"],
                })
            if best_length < len(previous_content):
                break

        payload = _window_payload([*overlap_fragments, *base_fragments], count_tokens)
        payload["overlap_source_spans"] = [
            {
                "page_num": fragment["page_num"],
                "source_char_start": fragment["source_char_start"],
                "source_char_end": fragment["source_char_end"],
            }
            for fragment in overlap_fragments
        ]
        overlapped_windows.append(payload)
    return overlapped_windows
