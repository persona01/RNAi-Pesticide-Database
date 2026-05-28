from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.downstream_reference_aggregator import (
    build_evidence_windows,
    build_page_chunks,
    score_page_evidence,
    select_classification_pages,
)


def _page(page_num: int, content: str, **extra):
    payload = {
        "page_num": page_num,
        "content": content,
        "text_content": content,
        "ocr_content": "",
        "image_count": 0,
        "large_image_count": 0,
    }
    payload.update(extra)
    return payload


class DownstreamReferenceAggregatorTests(unittest.TestCase):
    def test_rnai_schema_and_figure_terms_raise_evidence_score(self):
        high = _page(1, "Table 1 dsRNA target gene knockdown mortality LC50")
        low = _page(2, "Acknowledgements")

        self.assertGreater(score_page_evidence(high), score_page_evidence(low))
        self.assertGreaterEqual(high["evidence_score"], 3)

    def test_high_evidence_page_keeps_neighbor_context(self):
        pages = [
            _page(1, "background"),
            _page(2, "previous context"),
            _page(3, "dsRNA target gene mortality table"),
            _page(4, "next context"),
            _page(5, "references"),
        ]

        windows = build_evidence_windows(pages, context_pages=1)

        self.assertEqual([[2, 3, 4]], [[page["page_num"] for page in window] for window in windows])

    def test_low_evidence_pages_are_merged_into_larger_windows(self):
        pages = [_page(index, "background") for index in range(1, 21)]

        windows = build_evidence_windows(pages)

        self.assertEqual(3, len(windows))
        self.assertEqual([8, 8, 4], [len(window) for window in windows])

    def test_adaptive_windows_do_not_exceed_old_fixed_chunk_count(self):
        pages = [_page(index, "dsRNA target gene figure mortality") for index in range(1, 121)]

        windows = build_evidence_windows(pages)
        old_windows = build_page_chunks(pages, chunk_size=4, overlap=1)

        self.assertLessEqual(len(windows), len(old_windows))

    def test_classification_pages_include_first_and_high_evidence_pages(self):
        pages = [
            _page(1, "title"),
            _page(2, "background"),
            _page(3, "background"),
            _page(4, "background"),
            _page(5, "background"),
            _page(6, "results dsRNA target gene mortality"),
        ]

        selected = select_classification_pages(pages, max_pages=3)

        self.assertIn(1, [page["page_num"] for page in selected])
        self.assertIn(6, [page["page_num"] for page in selected])


if __name__ == "__main__":
    unittest.main()
