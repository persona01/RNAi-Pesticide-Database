"""Batch entry point for the new extraction path.

Examples:
    python -m services.paper_extraction.cli --papers 8 10 --output output/paper_extraction
    python -m services.paper_extraction.cli --pdf data/fixtures/ai_reader/8.pdf --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

try:  # load backend/.env when run as a standalone tool
    from runtime_env import load_backend_env

    load_backend_env()
except Exception:  # pragma: no cover - env file is optional
    pass

from services.paper_extraction import model as model_module
from services.paper_extraction import prompt as prompt_module
from services.paper_extraction.document import load_document
from services.paper_extraction.service import ExtractionOptions, extract

FIXTURE_DIR = Path(__file__).resolve().parents[2].parent / "data" / "fixtures" / "ai_reader"


def _fixture(index: int) -> str:
    return str(FIXTURE_DIR / f"{index}.pdf")


def document_summary(pdf_path: str, *, max_pages: int | None, with_images: bool) -> dict:
    document = load_document(pdf_path, max_pages=max_pages, with_images=False)
    return {
        "path": pdf_path,
        "pages": len(document.pages),
        "body_page_numbers": sorted(page.number for page in document.body_pages),
        "cut_page": document.cut_page,
        "cut_reason": document.cut_reason,
        "kept_chars": document.kept_chars,
        "excluded_chars": document.excluded_chars,
        "figure_pages_after_cut": document.figure_pages_after_cut,
        "images_planned": document.pages_for_images if with_images else [],
        "images_count": len(document.pages_for_images) if with_images else 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the new paper extraction path.")
    parser.add_argument("--pdf", action="append", default=[], help="PDF path; repeatable")
    parser.add_argument("--papers", nargs="+", type=int, default=[],
                        help="fixture indices under data/fixtures/ai_reader")
    parser.add_argument("--output", default="output/paper_extraction",
                        help="directory for per-paper JSON")
    parser.add_argument("--max-pages", type=int, default=30)
    parser.add_argument("--no-images", action="store_true", help="send text only")
    parser.add_argument("--dry-run", action="store_true",
                        help="parse the document and print its structure, no model call")
    args = parser.parse_args(argv)

    targets = list(args.pdf) + [_fixture(index) for index in args.papers]
    if not targets:
        parser.error("give at least one --pdf or --papers")

    print("prompt:", prompt_module.PROMPT_VERSION)
    if not args.dry_run:
        print("model:", model_module.DEFAULT_MODEL)

    os.makedirs(args.output, exist_ok=True)
    failures = 0
    for pdf_path in targets:
        name = Path(pdf_path).stem
        if args.dry_run:
            info = document_summary(pdf_path, max_pages=args.max_pages,
                                    with_images=not args.no_images)
            print(json.dumps(info, ensure_ascii=False))
            continue
        options = ExtractionOptions(max_pages=args.max_pages,
                                    with_images=not args.no_images)
        try:
            result = extract(pdf_path, options)
        except model_module.ModelError as exc:
            failures += 1
            print(f"{name}: model error {exc.kind}: {exc}", file=sys.stderr)
            continue
        path = os.path.join(args.output, f"{name}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        summary = result["summary"]
        print(f"{name}: rows={summary['rows']} mixed={summary['rows_with_mixed']} "
              f"unattached={summary['unattached_entries']} -> {path}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
