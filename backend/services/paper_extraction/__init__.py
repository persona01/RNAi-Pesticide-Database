"""New paper extraction path: text + page images, positions, and a mixed column.

Kept independent of the legacy Reader pipeline so the two can run side by side
until the new path is shown to work.
"""

from .document import Document, Page, load_document
from .service import ExtractionOptions, extract
from .validate import ValidationResult, validate

__all__ = [
    "Document",
    "Page",
    "load_document",
    "ExtractionOptions",
    "extract",
    "validate",
    "ValidationResult",
]
