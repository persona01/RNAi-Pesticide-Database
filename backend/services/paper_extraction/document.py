"""Read a PDF into pages of text plus page images, and cut the back matter.

This package is independent of the legacy Reader pipeline: nothing here imports
services.ai_reader_pipeline or services.ai_article_search_*.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import fitz

# Headings that end the scientific body. Matched against a whole line after
# numbering and punctuation are removed, so "7. REFERENCES:" also matches.
HEADINGS = {
    "references",
    "reference",
    "references cited",
    "references and notes",
    "bibliography",
    "literature cited",
    "literature references",
}
ACK_HEADINGS = {
    "acknowledgement",
    "acknowledgements",
    "acknowledgment",
    "acknowledgments",
}
# A heading that starts the body again ends an acknowledgements block.
ACK_END_HEADINGS = {
    "abstract",
    "introduction",
    "materials and methods",
    "methods",
    "results",
    "discussion",
    "conclusion",
    "conclusions",
    "data availability",
    "supplementary material",
    "appendix",
}
CAPTION = re.compile(r"^\s*(?:table|fig(?:ure)?)\s*\d+", re.IGNORECASE)

_NUMBERING = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+")


def normalized_heading(line: str) -> str:
    """Return a heading key: numbering, whitespace, dots and colons removed."""
    text = _NUMBERING.sub("", line.strip())
    text = re.sub(r"[\s.:]+", " ", text.casefold()).strip()
    return text


@dataclass
class Page:
    number: int
    text: str
    image_png: bytes | None = None


@dataclass
class Document:
    path: str
    pages: list[Page]
    body_pages: list[Page]
    cut_page: int | None = None
    cut_reason: str = ""
    kept_chars: int = 0
    excluded_chars: int = 0
    figure_pages_after_cut: list[int] = field(default_factory=list)

    @property
    def pages_for_images(self) -> list[int]:
        """Pages whose images are sent: everything in the body plus later figure pages."""
        keep = {p.number for p in self.body_pages}
        keep.update(self.figure_pages_after_cut)
        return sorted(keep)

    def subset(self, start: int, end: int) -> "Document":
        """A view over pages ``start..end`` (1-based, inclusive) with the same cut."""
        pages = [p for p in self.pages if start <= p.number <= end]
        body = [p for p in self.body_pages if start <= p.number <= end]
        figures = [n for n in self.figure_pages_after_cut if start <= n <= end]
        return Document(path=self.path, pages=pages, body_pages=body,
                        cut_page=self.cut_page, cut_reason=self.cut_reason,
                        kept_chars=sum(len(p.text) for p in body),
                        excluded_chars=self.excluded_chars,
                        figure_pages_after_cut=figures)


def split_back_matter(pages: list[Page]) -> tuple[list[Page], int | None, str, int, int, list[int]]:
    """Cut references/acknowledgements; return body pages and cut metadata."""
    body: list[Page] = []
    cut: str | None = None
    first_cut: str = ""
    first_cut_page: int | None = None
    kept = excluded = 0
    tail_by_page: dict[int, str] = {}

    for page in pages:
        kept_parts: list[str] = []
        tail_parts: list[str] = []
        cursor = 0
        content = page.text
        events: list[tuple[int, str]] = []
        for match in re.finditer(r"(?m)^[^\r\n]*", content):
            raw = match.group(0).strip()
            if not raw:
                continue
            heading = normalized_heading(raw)
            if heading in HEADINGS:
                events.append((match.start(), "references"))
            elif heading in ACK_HEADINGS:
                events.append((match.start(), "acknowledgements"))
            elif cut == "acknowledgements" and heading in ACK_END_HEADINGS:
                events.append((match.start(), "resume"))

        for position, event in events:
            if cut is None:
                kept_parts.append(content[cursor:position])
            else:
                tail_parts.append(content[cursor:position])
            cursor = position
            if event == "resume":
                cut = None
                continue
            if cut is None:
                cut = event
                if not first_cut:
                    first_cut = event
                    first_cut_page = page.number
        if cut is None:
            kept_parts.append(content[cursor:])
        else:
            tail_parts.append(content[cursor:])

        kept_text = "".join(kept_parts).strip()
        if kept_text:
            body.append(Page(number=page.number, text=kept_text))
            kept += len(kept_text)
        tail_text = "".join(tail_parts)
        if tail_text:
            tail_by_page[page.number] = tail_text
            excluded += len(tail_text)

    figure_pages = [
        number for number, text in tail_by_page.items()
        if any(CAPTION.match(line) for line in text.splitlines())
    ]
    return body, first_cut_page, first_cut, kept, excluded, sorted(figure_pages)


def load_document(path: str, *, max_pages: int | None = 30, dpi: int = 150,
                  with_images: bool = True) -> Document:
    """Parse a PDF into pages, cut the back matter, and render page images."""
    doc = fitz.open(path)
    try:
        limit = len(doc) if max_pages is None else min(len(doc), int(max_pages))
        pages = []
        for index in range(limit):
            page = doc[index]
            pages.append(Page(number=index + 1, text=page.get_text("text")))
        body, cut_page, reason, kept, excluded, figure_pages = split_back_matter(pages)
        if with_images:
            for page in pages:
                page.image_png = doc[page.number - 1].get_pixmap(dpi=dpi).tobytes("png")
        return Document(
            path=path,
            pages=pages,
            body_pages=body,
            cut_page=cut_page,
            cut_reason=reason,
            kept_chars=kept,
            excluded_chars=excluded,
            figure_pages_after_cut=figure_pages,
        )
    finally:
        doc.close()
