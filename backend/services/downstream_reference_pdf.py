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


class DownstreamReferencePdfParser:
    """PDF parser that classifies pages and optionally OCRs image-heavy pages."""

    def _classify_page(self, page: fitz.Page) -> str:
        has_large_images = False
        for img in page.get_images():
            if img[2] * img[3] > 50000:
                has_large_images = True
                break

        text = page.get_text("text")
        text_ratio = len(text) / max(page.rect.width * page.rect.height, 1)

        if has_large_images or (text_ratio < 0.005 and len(text) > 0):
            return "complex"
        if len(text.strip()) == 0:
            return "scanned"
        return "text"

    def _ocr_page(self, page: fitz.Page) -> str:
        if pytesseract is None or Image is None:
            return ""

        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        text = pytesseract.image_to_string(image)
        return "\n".join([line.strip() for line in text.split("\n") if line.strip()])

    def parse_pdf(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        max_pages: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        doc = fitz.open(file_path)
        pages_content: List[Dict[str, Any]] = []
        total_pages = min(len(doc), int(max_pages)) if max_pages else len(doc)
        last_reported_percent = 0

        try:
            for page_index in range(total_pages):
                page = doc[page_index]
                page_type = self._classify_page(page)
                text = page.get_text("text")
                cleaned_text = "\n".join(
                    [line.strip() for line in text.split("\n") if line.strip()]
                )

                if page_type != "text" and not cleaned_text.strip():
                    cleaned_text = self._ocr_page(page)

                pages_content.append(
                    {
                        "page_num": page_index + 1,
                        "page_type": page_type,
                        "content": cleaned_text,
                        "file_name": os.path.basename(file_path),
                    }
                )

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
