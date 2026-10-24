import os
from typing import Any, Callable, Dict, List, Optional

import fitz

try:
    from PIL import Image
except Exception:
    Image = None

try:
    import pytesseract
except Exception:
    pytesseract = None


class AIArticleSearchPdfParser:
    """PDF parser that classifies pages and optionally OCRs image-heavy pages."""

    def _clean_text(self, text: str) -> str:
        return "\n".join([line.strip() for line in text.split("\n") if line.strip()])

    def _analyze_page(self, page: fitz.Page) -> Dict[str, Any]:
        images = page.get_images()
        large_image_count = sum(1 for img in images if img[2] * img[3] > 50000)
        text = page.get_text("text")
        cleaned_text = self._clean_text(text)
        text_ratio = len(text) / max(page.rect.width * page.rect.height, 1)

        if large_image_count > 0 or (text_ratio < 0.005 and len(cleaned_text) > 0):
            page_type = "complex"
        elif not cleaned_text:
            page_type = "scanned"
        else:
            page_type = "text"

        return {
            "page_type": page_type,
            "text_content": cleaned_text,
            "ocr_content": "",
            "image_count": len(images),
            "large_image_count": large_image_count,
            "text_ratio": text_ratio,
            "evidence_score": 0,
        }

    def _ocr_page(self, page: fitz.Page) -> str:
        if pytesseract is None or Image is None:
            return ""

        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        text = pytesseract.image_to_string(image)
        return "\n".join([line.strip() for line in text.split("\n") if line.strip()])

    def _should_ocr(self, analysis: Dict[str, Any]) -> bool:
        if analysis["page_type"] == "scanned":
            return True
        if analysis["page_type"] != "complex":
            return False
        return analysis["large_image_count"] > 0 or analysis["text_ratio"] < 0.005

    def _compose_content(self, text_content: str, ocr_content: str) -> str:
        if text_content and ocr_content:
            return f"[Text extraction]\n{text_content}\n\n[OCR]\n{ocr_content}"
        return text_content or ocr_content

    def parse_pdf(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        max_pages: Optional[int] = None,
        cancel_callback=None,
    ) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        doc = fitz.open(file_path)
        pages_content: List[Dict[str, Any]] = []
        total_pages = min(len(doc), int(max_pages)) if max_pages else len(doc)
        last_reported_percent = 0

        try:
            for page_index in range(total_pages):
                if cancel_callback:
                    cancel_callback()
                page = doc[page_index]
                analysis = self._analyze_page(page)

                if self._should_ocr(analysis):
                    analysis["ocr_content"] = self._ocr_page(page)

                analysis["content"] = self._compose_content(
                    analysis["text_content"],
                    analysis["ocr_content"],
                )
                analysis["page_num"] = page_index + 1
                analysis["file_name"] = os.path.basename(file_path)
                pages_content.append(analysis)

                if progress_callback:
                    current_percent = int(((page_index + 1) / total_pages) * 100) if total_pages else 100
                    rounded_percent = min(100, (current_percent // 10) * 10)
                    if rounded_percent >= 10 and rounded_percent > last_reported_percent:
                        last_reported_percent = rounded_percent
                        progress_callback(page_index + 1, total_pages)

            if progress_callback and last_reported_percent < 100:
                progress_callback(total_pages, total_pages)
        finally:
            doc.close()

        return pages_content

