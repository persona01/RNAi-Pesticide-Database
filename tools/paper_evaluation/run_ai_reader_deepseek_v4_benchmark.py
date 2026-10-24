"""Run the frozen AI_Reader benchmark without changing the production pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from config import DEEPSEEK_MODEL  # noqa: E402
from services.ai_article_search_processor import AIArticleSearchProcessor  # noqa: E402


DEFAULT_PAPERS = tuple(range(1, 11))
VARIANTS = ("single_pass",)
PAPER_METADATA = {
    1: {
        "doi": "10.1016/j.pestbp.2025.106558",
        "label": "nanoparticle and naked dsRNA systemic delivery",
    },
    2: {
        "doi": "10.3390/ijms23063267",
        "label": "ISWI and BRM RNAi reproduction study in Tuta absoluta",
    },
    3: {
        "doi": "10.3389/fpls.2021.728652",
        "label": "foliar spray SIGS",
    },
    4: {
        "doi": "10.7717/peerj.2673",
        "label": "exogenous dsRNA, PITIGS, and stable HIGS",
    },
    5: {
        "doi": "10.1111/pbi.14321",
        "label": "mismatch-corrected plant dsRNA against two insect pests",
    },
    6: {
        "doi": "10.1016/j.pestbp.2024.105905",
        "label": "egg soaking dose and fragment study",
    },
    7: {
        "doi": "10.1016/j.jinsphys.2025.104825",
        "label": "nanoparticle-enabled oral dsRNA delivery in two orthopteran pests",
    },
    8: {
        "doi": "10.1016/j.jinsphys.2015.06.006",
        "label": "multi-target in-planta HIGS",
    },
    9: {
        "doi": "10.1002/ps.7078",
        "label": "ThrRS RNAi target across three rice planthoppers",
    },
    10: {
        "doi": "10.3389/fphys.2020.00123",
        "label": "enhanced RNAi efficiency in Helicoverpa armigera",
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def git_commit() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def configure_processor_variant(
    processor: AIArticleSearchProcessor,
    variant: str,
) -> AIArticleSearchProcessor:
    """Return the production processor; the retired full path is unavailable."""
    if variant == "full":
        raise RuntimeError(
            "The historical identity-first full path was retired; "
            "use the single_pass production baseline."
        )
    if variant != "single_pass":
        raise ValueError(f"Unknown variant: {variant}")
    return processor


def output_path(output_root: Path, variant: str, paper_index: int) -> Path:
    return output_root / "runs" / variant / f"paper_{paper_index:02d}.json"


def run_one(
    paper_index: int,
    variant: str,
    output_root: Path,
    force: bool = False,
    freeze_manifest: Path | None = None,
) -> dict[str, Any]:
    destination = output_path(output_root, variant, paper_index)
    if destination.exists() and not force:
        existing = json.loads(destination.read_text(encoding="utf-8"))
        if existing.get("status") == "success":
            print(f"SKIP paper_{paper_index:02d} {variant}: completed")
            return existing

    pdf_path = REPO_ROOT / "data" / "fixtures" / "ai_reader" / f"{paper_index}.pdf"
    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    started_at = datetime.now(timezone.utc)
    start = time.perf_counter()
    payload: dict[str, Any] = {
        "schema_version": "ai-reader-deepseek-v4-benchmark-run-v1",
        "paper_index": paper_index,
        "paper": PAPER_METADATA[paper_index],
        "variant": variant,
        "pdf_path": str(pdf_path.relative_to(REPO_ROOT)),
        "pdf_sha256": sha256_file(pdf_path),
        "model_id": DEEPSEEK_MODEL,
        "git_commit": git_commit(),
        "started_at": started_at.isoformat(),
        "status": "running",
    }
    if freeze_manifest is not None:
        freeze = json.loads(freeze_manifest.read_text(encoding="utf-8"))
        if freeze["paper_index"] != paper_index:
            raise ValueError(
                "Freeze manifest paper index does not match requested paper."
            )
        payload.update(
            {
                "freeze_manifest_path": str(
                    freeze_manifest.resolve().relative_to(REPO_ROOT)
                ).replace("\\", "/"),
                "freeze_manifest_sha256": sha256_file(freeze_manifest),
            }
        )
    atomic_write_json(destination, payload)

    print(f"RUN paper_{paper_index:02d} {variant}")
    try:
        processor = configure_processor_variant(AIArticleSearchProcessor(), variant)
        process_output = processor.run_pdf(str(pdf_path))
        public_result = process_output.public_result
        internal_result = process_output.internal_result
        payload.update(
            {
                "status": "success",
                "public_result": public_result,
                "internal_result": internal_result,
                "prompt_version": public_result.get("prompt_version"),
                "pipeline_version": public_result.get("pipeline_version"),
                "curation_policy_version": public_result.get(
                    "curation_policy_version"
                ),
            }
        )
    except Exception as exc:
        payload.update(
            {
                "status": "error",
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
            }
        )
    finally:
        payload["ended_at"] = datetime.now(timezone.utc).isoformat()
        payload["elapsed_seconds"] = round(time.perf_counter() - start, 3)
        atomic_write_json(destination, payload)

    if payload["status"] != "success":
        raise RuntimeError(
            f"paper_{paper_index:02d} {variant} failed: {payload['error']}"
        )
    return payload


def write_manifest(
    output_root: Path,
    papers: list[int],
    variants: list[str],
    freeze_manifest: Path | None = None,
) -> None:
    manifest = {
        "schema_version": "ai-reader-deepseek-v4-benchmark-manifest-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_id": DEEPSEEK_MODEL,
        "papers": [
            {"paper_index": index, **PAPER_METADATA[index]}
            for index in DEFAULT_PAPERS
        ],
        "requested_papers_this_invocation": papers,
        "variants": {
            "single_pass": "production single-pass extract_records path",
        },
        "selected_variants": variants,
        "run_policy": {
            "repetitions": 1,
            "pressure_tests": False,
            "selection": (
                "pre-frozen random retrospective test"
                if freeze_manifest is not None
                else "requested papers from the frozen development PDF set"
            ),
            "accuracy_reference": (
                "pre-frozen V4 Gold against original paper"
                if freeze_manifest is not None
                else "independent GPT review against original paper"
            ),
            "independent_gpt_judgment": freeze_manifest is None,
            "database_alignment_used": False,
        },
        "source_manifest": (
            str(freeze_manifest.resolve().relative_to(REPO_ROOT)).replace("\\", "/")
            if freeze_manifest is not None
            else "data/fixtures/ai_reader/frozen_ai_reader_v8_manifest.json"
        ),
        "git_commit": git_commit(),
    }
    if freeze_manifest is not None:
        manifest["freeze_manifest_path"] = str(
            freeze_manifest.resolve().relative_to(REPO_ROOT)
        ).replace("\\", "/")
        manifest["freeze_manifest_sha256"] = sha256_file(freeze_manifest)
    atomic_write_json(output_root / "manifest.json", manifest)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT
        / "docs"
        / "paper_evaluation"
        / "ai_reader_deepseek_v4",
    )
    parser.add_argument(
        "--papers",
        nargs="+",
        type=int,
        default=list(DEFAULT_PAPERS),
        choices=sorted(PAPER_METADATA),
    )
    parser.add_argument(
        "--variant",
        choices=("single_pass",),
        default="single_pass",
    )
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--freeze-manifest",
        type=Path,
        help="Pre-run Gold freeze manifest to bind into every run artifact.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    papers = list(dict.fromkeys(args.papers))
    variants = [args.variant]
    freeze_manifest = (
        args.freeze_manifest.resolve() if args.freeze_manifest else None
    )
    write_manifest(args.output, papers, variants, freeze_manifest)
    for paper_index in papers:
        for variant in variants:
            run_one(
                paper_index,
                variant,
                args.output,
                force=args.force,
                freeze_manifest=freeze_manifest,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
