from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.downstream_reference_extractor import DownstreamReferenceProcessor


def _page(page_num: int, content: str):
    return {
        "page_num": page_num,
        "page_type": "text",
        "content": content,
        "text_content": content,
        "ocr_content": "",
        "image_count": 0,
        "large_image_count": 0,
        "text_ratio": 0.01,
        "evidence_score": 0,
        "file_name": "paper.pdf",
    }


class _FakeParser:
    def __init__(self, pages):
        self.pages = pages

    def parse_pdf(self, file_path, progress_callback=None, max_pages=None):
        return list(self.pages)


class DownstreamReferenceProcessorTests(unittest.TestCase):
    def _processor(self, pages, classification, extracted_records):
        processor = DownstreamReferenceProcessor.__new__(DownstreamReferenceProcessor)
        processor.parser = _FakeParser(pages)
        processor.classification_inputs = []
        processor.extraction_inputs = []

        def classify(document_text, **_kwargs):
            processor.classification_inputs.append(document_text)
            return classification

        def extract_records(category, chunk_text, **_kwargs):
            processor.extraction_inputs.append((category, chunk_text))
            return list(extracted_records)

        processor.classify = classify
        processor.extract_records = extract_records
        return processor

    def test_classification_uses_evidence_pages_not_only_first_five(self):
        pages = [
            _page(1, "title"),
            _page(2, "background"),
            _page(3, "background"),
            _page(4, "background"),
            _page(5, "background"),
            _page(6, "background"),
            _page(7, "results dsRNA target gene mortality"),
        ]
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "ok"},
            [{"target_gene": "CHS1"}],
        )

        processor.process_pdf("paper.pdf")

        self.assertEqual(1, len(processor.classification_inputs))
        self.assertIn("--- Page 7 ---", processor.classification_inputs[0])

    def test_extraction_call_count_follows_evidence_windows(self):
        pages = [
            _page(1, "title"),
            _page(2, "background"),
            _page(3, "results dsRNA target gene mortality"),
            _page(4, "background"),
            _page(5, "background"),
            _page(6, "background"),
            _page(7, "background"),
            _page(8, "Table LC50 dosage dsRNA target gene"),
        ]
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "ok"},
            [{"target_gene": "CHS1"}],
        )

        processor.process_pdf("paper.pdf")

        self.assertEqual(2, len(processor.extraction_inputs))
        self.assertIn("--- Page 3 ---", processor.extraction_inputs[0][1])
        self.assertIn("--- Page 8 ---", processor.extraction_inputs[1][1])

    def test_process_pdf_keeps_return_shape(self):
        pages = [_page(1, "abstract dsRNA target gene")]
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "ok"},
            [{"target_gene": "CHS1"}],
        )

        result = processor.process_pdf("paper.pdf")

        self.assertFalse(result["is_irrelevant"])
        self.assertEqual("sigs", result["category"])
        self.assertEqual("ok", result["classification_reasoning"])
        self.assertEqual([{"target_gene": "CHS1"}], result["records"])
        self.assertIn("normalized_records", result)
        self.assertEqual("CHS1", result["normalized_records"][0]["Target Gene"])


if __name__ == "__main__":
    unittest.main()
