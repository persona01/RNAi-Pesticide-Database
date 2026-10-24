"""Prepare isolated, page-grounded GPT review packets for ten AI Reader PDFs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import fitz


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDF_DIR = ROOT / "data" / "fixtures" / "ai_reader"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def build_page_manifest(pdf_path: Path) -> dict[str, Any]:
    pdf_bytes = pdf_path.read_bytes()
    with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
        pages = []
        for number, page in enumerate(document, start=1):
            text = page.get_text("text", sort=True)
            pages.append({"page": number, "text": text, "text_sha256": sha256_bytes(text.encode("utf-8"))})
    return {
        "schema_version": "paper-grounded-page-manifest-v1",
        "file_name": pdf_path.name,
        "file_sha256": sha256_bytes(pdf_bytes),
        "page_count": len(pages),
        "pages": pages,
    }


def gold_template(index: int, manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "paper-grounded-reader-gold-v1",
        "paper_index": index,
        "file_name": manifest["file_name"],
        "file_sha256": manifest["file_sha256"],
        "review_boundary": "paper_only_blinded_to_ai_and_database",
        "review_status": "pending_independent_gpt_review",
        "review_model": None,
        "reviewed_at": None,
        "title": None,
        "doi": None,
        "evidence_spans": [],
        "gold_records": [],
        "uncertain_items": [],
        "review_notes": [],
    }


def judgment_template(index: int, manifest: dict[str, Any], ai: dict[str, Any]) -> dict[str, Any]:
    entity_types = ("strategy_category", "target_pest", "target_gene", "rna_type")
    return {
        "schema_version": "paper-grounded-reader-judgment-v1",
        "paper_index": index,
        "file_sha256": manifest["file_sha256"],
        "review_boundary": "independent_gpt_comparison_after_gold_freeze",
        "review_status": "pending_independent_gpt_judgment",
        "review_model": None,
        "reviewed_at": None,
        "gold_record_count": None,
        "ai_record_count": int(ai.get("record_count") or len(ai.get("normalized_records") or [])),
        "entity_counts": {key: {"tp": 0, "fp": 0, "fn": 0, "uncertain": 0} for key in entity_types},
        "record_counts": {"tp": 0, "fp": 0, "fn": 0, "uncertain": 0},
        "record_matches": [],
        "field_counts": {},
        "normalization": {"correct": 0, "total": 0, "uncertain": 0},
        "error_types": {
            "entity_omission": 0,
            "non_experimental_entity_extraction": 0,
            "cross_experiment_field_binding": 0,
            "incorrect_merge": 0,
            "incorrect_split": 0,
            "unsupported_completion": 0,
            "normalization_error": 0,
        },
        "judgments": [],
        "uncertain_items": [],
    }


def prepare(pdf_dir: Path, report_path: Path, output_dir: Path) -> dict[str, Any]:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    papers = {int(item["index"]): item for item in report.get("papers", [])}
    expected = set(range(1, 11))
    if set(papers) != expected:
        raise ValueError(f"AI report must contain paper indices 1-10 exactly; found {sorted(papers)}")

    pipeline_versions = {str(item.get("ai", {}).get("pipeline_version") or "") for item in papers.values()}
    prompt_versions = {str(item.get("ai", {}).get("prompt_version") or "") for item in papers.values()}
    if len(pipeline_versions) != 1 or "" in pipeline_versions:
        raise ValueError(f"AI pipeline version must be uniform and non-empty: {pipeline_versions}")
    if len(prompt_versions) != 1 or "" in prompt_versions:
        raise ValueError(f"AI prompt version must be uniform and non-empty: {prompt_versions}")

    output_dir.mkdir(parents=True, exist_ok=True)
    package_files = []
    for index in sorted(papers):
        paper = papers[index]
        pdf_path = pdf_dir / f"{index}.pdf"
        manifest = build_page_manifest(pdf_path)
        paper_dir = output_dir / f"paper_{index:02d}"
        paper_dir.mkdir(parents=True, exist_ok=True)
        payloads = {
            "page_manifest.json": manifest,
            "gold_template.json": gold_template(index, manifest),
            "ai_predictions.json": {
                "schema_version": "frozen-ai-reader-predictions-v1",
                "paper_index": index,
                "file_sha256": manifest["file_sha256"],
                "pipeline_version": paper["ai"]["pipeline_version"],
                "prompt_version": paper["ai"]["prompt_version"],
                "policy_version": paper["ai"].get("policy_version"),
                "category": paper["ai"].get("category"),
                "record_count": paper["ai"].get("record_count"),
                "normalized_records": paper["ai"].get("normalized_records") or [],
            },
            "judgment_template.json": judgment_template(index, manifest, paper["ai"]),
        }
        for name, payload in payloads.items():
            path = paper_dir / name
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            package_files.append({"path": path.relative_to(output_dir).as_posix(), "sha256": sha256_bytes(path.read_bytes())})

    instructions = output_dir / "REVIEW_INSTRUCTIONS.md"
    instructions.write_text(
        """# AI Reader independent GPT review\n\n"
        "Stage 1 reviewers may read only `page_manifest.json` and `gold_template.json`. "
        "They must not read `ai_predictions.json`, database rows, or historical comparisons. "
        "Every populated gold value must cite one or more evidence spans with page number and a short verbatim quote.\n\n"
        "Stage 2 reviewers may begin only after the gold file is frozen. They compare that gold, "
        "the page manifest, and `ai_predictions.json`, then complete `judgment_template.json`. "
        "Unclear claims are `uncertain` and excluded from metric denominators. A database mismatch is never evidence of an AI error.\n"
        """,
        encoding="utf-8",
    )
    package_files.append({"path": instructions.relative_to(output_dir).as_posix(), "sha256": sha256_bytes(instructions.read_bytes())})
    package = {
        "schema_version": "paper-grounded-reader-review-package-v1",
        "paper_count": 10,
        "source_report": str(report_path.resolve()),
        "source_report_sha256": sha256_bytes(report_path.read_bytes()),
        "pipeline_version": next(iter(pipeline_versions)),
        "prompt_version": next(iter(prompt_versions)),
        "files": package_files,
    }
    package_path = output_dir / "package_manifest.json"
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return package


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare ten isolated GPT review packets from a frozen AI Reader run.")
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    package = prepare(args.pdf_dir.resolve(), args.report.resolve(), args.output.resolve())
    print(json.dumps(package, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
