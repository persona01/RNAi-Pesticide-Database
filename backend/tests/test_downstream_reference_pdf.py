from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.downstream_reference_pdf import DownstreamReferencePdfParser


class _Rect:
    width = 10
    height = 10


class _FakePage:
    def __init__(self, text: str, images=None):
        self._text = text
        self._images = images or []
        self.rect = _Rect()
        self.text_calls = 0

    def get_text(self, kind: str):
        self.text_calls += 1
        self.last_text_kind = kind
        return self._text

    def get_images(self):
        return list(self._images)


class _FakeDoc:
    def __init__(self, pages):
        self.pages = pages
        self.closed = False

    def __len__(self):
        return len(self.pages)

    def __getitem__(self, index):
        return self.pages[index]

    def close(self):
        self.closed = True


class DownstreamReferencePdfParserTests(unittest.TestCase):
    def test_text_page_extracts_text_once_and_skips_ocr(self):
        page = _FakePage("Abstract\nRNAi text")
        doc = _FakeDoc([page])
        parser = DownstreamReferencePdfParser()

        with patch("services.downstream_reference_pdf.os.path.exists", return_value=True), \
             patch("services.downstream_reference_pdf.fitz.open", return_value=doc), \
             patch.object(parser, "_ocr_page", return_value="OCR text") as ocr:
            pages = parser.parse_pdf("paper.pdf")

        self.assertEqual(1, page.text_calls)
        ocr.assert_not_called()
        self.assertEqual("text", pages[0]["page_type"])
        self.assertEqual("Abstract\nRNAi text", pages[0]["text_content"])
        self.assertEqual("", pages[0]["ocr_content"])
        self.assertEqual("Abstract\nRNAi text", pages[0]["content"])

    def test_scanned_page_triggers_ocr(self):
        page = _FakePage("")
        doc = _FakeDoc([page])
        parser = DownstreamReferencePdfParser()

        with patch("services.downstream_reference_pdf.os.path.exists", return_value=True), \
             patch("services.downstream_reference_pdf.fitz.open", return_value=doc), \
             patch.object(parser, "_ocr_page", return_value="OCR-only target gene") as ocr:
            pages = parser.parse_pdf("paper.pdf")

        ocr.assert_called_once_with(page)
        self.assertEqual("scanned", pages[0]["page_type"])
        self.assertEqual("OCR-only target gene", pages[0]["content"])

    def test_complex_page_with_partial_text_still_triggers_ocr(self):
        large_image = (0, 0, 400, 400)
        page = _FakePage("Fig. 1", images=[large_image])
        doc = _FakeDoc([page])
        parser = DownstreamReferencePdfParser()

        with patch("services.downstream_reference_pdf.os.path.exists", return_value=True), \
             patch("services.downstream_reference_pdf.fitz.open", return_value=doc), \
             patch.object(parser, "_ocr_page", return_value="mortality 80% dsRNA") as ocr:
            pages = parser.parse_pdf("paper.pdf")

        ocr.assert_called_once_with(page)
        self.assertEqual("complex", pages[0]["page_type"])
        self.assertIn("[Text extraction]", pages[0]["content"])
        self.assertIn("Fig. 1", pages[0]["content"])
        self.assertIn("[OCR]", pages[0]["content"])
        self.assertIn("mortality 80% dsRNA", pages[0]["content"])


if __name__ == "__main__":
    unittest.main()
