"""Validate and summarize the deterministic AI Reader benchmark V4."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = REPO_ROOT / "docs" / "paper_evaluation" / "ai_reader_deepseek_v4"
V4_ROOT = ROOT / "benchmark_v4"
DEFAULT_GOLD = V4_ROOT / "gold" / "paper_01.json"
DEFAULT_JUDGMENT = V4_ROOT / "judgments" / "paper_01.json"
DEFAULT_OUTPUT_JSON = V4_ROOT / "EVALUATION.json"
DEFAULT_OUTPUT_MD = V4_ROOT / "REPORT.md"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scores(tp: int, fp: int, fn: int) -> dict[str, float | None]:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    return {"precision": precision, "recall": recall, "f1": f1}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def public_records(run: dict[str, Any]) -> dict[str, dict[str, Any]]:
    records = {}
    for item in run["public_result"]["display_records"]:
        projection_id = item["projection_id"]
        _require(
            projection_id not in records,
            f"duplicate public projection_id: {projection_id}",
        )
        records[projection_id] = item["record"]
    return records


def validate_public_reference(
    item: dict[str, Any],
    records: dict[str, dict[str, Any]],
) -> None:
    projection_id = item["projection_id"]
    field = item["public_field"]
    value = item["public_value"]
    _require(
        projection_id in records,
        f"public projection not found: {projection_id}",
    )
    actual = records[projection_id].get(field)
    _require(
        actual == value,
        f"public value mismatch for {projection_id}/{field}: "
        f"expected={value!r}, actual={actual!r}",
    )


def validate_and_summarize(
    gold: dict[str, Any],
    judgment: dict[str, Any],
    run: dict[str, Any],
    *,
    gold_path: Path,
    run_path: Path,
) -> dict[str, Any]:
    _require(
        gold["schema_version"] == "ai-reader-semantic-gold-v4",
        "unexpected V4 Gold schema",
    )
    _require(
        judgment["schema_version"] == "ai-reader-semantic-judgment-v4",
        "unexpected V4 judgment schema",
    )
    _require(
        gold["benchmark_version"] == judgment["benchmark_version"],
        "Gold and judgment benchmark versions differ",
    )
    judgment_gold_path = (REPO_ROOT / judgment["gold_path"]).resolve()
    _require(
        judgment_gold_path == gold_path.resolve(),
        "judgment Gold path differs from evaluated Gold path",
    )
    _require(
        file_sha256(gold_path) == judgment["gold_file_sha256"],
        "V4 Gold SHA-256 mismatch",
    )
    _require(
        file_sha256(run_path) == judgment["prediction_file_sha256"],
        "frozen prediction SHA-256 mismatch",
    )
    _require(
        run["paper_index"] == gold["paper_index"] == judgment["paper_index"],
        "paper index mismatch",
    )
    _require(
        run["pdf_sha256"] == gold["pdf_sha256"],
        "Gold and frozen run PDF SHA-256 differ",
    )
    _require(run.get("status") == "success", "frozen prediction run is not successful")

    revision_manifest: dict[str, Any] | None = None
    revision_path_value = judgment.get("standard_revision_manifest_path")
    if revision_path_value:
        revision_path = REPO_ROOT / revision_path_value
        _require(revision_path.is_file(), "standard revision manifest not found")
        _require(
            file_sha256(revision_path)
            == judgment["standard_revision_manifest_sha256"],
            "standard revision manifest SHA-256 mismatch",
        )
        revision_manifest = read_json(revision_path)
        _require(
            revision_manifest["effective_benchmark_version"]
            == judgment.get("effective_benchmark_version"),
            "effective benchmark version differs from revision manifest",
        )

    freeze_path_value = judgment.get("freeze_manifest_path")
    if freeze_path_value:
        freeze_path = REPO_ROOT / freeze_path_value
        _require(freeze_path.is_file(), "freeze manifest not found")
        _require(
            file_sha256(freeze_path) == judgment["freeze_manifest_sha256"],
            "freeze manifest SHA-256 mismatch",
        )
        freeze = read_json(freeze_path)
        if "papers" in freeze:
            matching_papers = [
                item
                for item in freeze["papers"]
                if item["paper_index"] == gold["paper_index"]
            ]
            _require(
                len(matching_papers) == 1,
                "suite freeze must contain the evaluated paper exactly once",
            )
            frozen_paper = matching_papers[0]
            frozen_run_path = (freeze_path.parent / frozen_paper["path"]).resolve()
            _require(
                frozen_run_path == run_path.resolve(),
                "suite freeze prediction path differs from evaluated run",
            )
            _require(
                frozen_paper["sha256"] == judgment["prediction_file_sha256"],
                "suite freeze prediction SHA-256 mismatch",
            )
            _require(
                freeze["model_id"] == run["model_id"],
                "prediction model differs from suite freeze",
            )
            freeze = None
        else:
            _require(
                freeze["paper_index"] == gold["paper_index"],
                "freeze manifest paper index mismatch",
            )
        if freeze is None:
            pass
        else:
            revised_file_hashes: dict[str, str] = {}
            if revision_manifest is not None:
                _require(
                    revision_manifest["parent_freeze_manifest_path"]
                    == freeze_path_value,
                    "revision manifest parent freeze path mismatch",
                )
                _require(
                    revision_manifest["parent_freeze_manifest_sha256"]
                    == judgment["freeze_manifest_sha256"],
                    "revision manifest parent freeze SHA-256 mismatch",
                )
                revised_file_hashes = {
                    item["path"]: item["sha256"]
                    for item in revision_manifest["revised_files"]
                }
                frozen_paths = {
                    item["path"] for item in freeze["frozen_files"]
                }
                _require(
                    set(revised_file_hashes) <= frozen_paths,
                    "revision manifest includes a file outside the parent freeze",
                )
            for frozen_file in freeze["frozen_files"]:
                # Runtime implementation hashes identify the code that produced the
                # historical prediction.  A later V4 implementation must not make
                # that frozen prediction scientifically invalid merely because the
                # live source tree evolved.  Immutable paper, Gold, policy, and
                # standard artifacts remain verified below; runtime hashes stay as
                # provenance metadata in the freeze manifest.
                frozen_name = str(frozen_file["path"])
                if frozen_name.startswith(("backend/", "tools/")):
                    continue
                frozen_path = REPO_ROOT / frozen_file["path"]
                _require(
                    frozen_path.is_file(),
                    f"frozen file not found: {frozen_path}",
                )
                expected_hash = revised_file_hashes.get(
                    frozen_file["path"], frozen_file["sha256"]
                )
                _require(
                    file_sha256(frozen_path) == expected_hash,
                    f"frozen file SHA-256 mismatch: {frozen_file['path']}",
                )
            _require(
                run["model_id"] in freeze["allowed_model_ids"],
                "prediction model is not allowed by freeze manifest",
            )
            gold_frozen_at = datetime.fromisoformat(freeze["gold_frozen_at"])
            run_started_at = datetime.fromisoformat(run["started_at"])
            _require(
                run_started_at > gold_frozen_at,
                "prediction started before Gold freeze",
            )

    gold_ids = [item["gold_fact_id"] for item in gold["facts"]]
    _require(len(gold_ids) == len(set(gold_ids)), "duplicate V4 Gold fact ID")
    _require(len(gold_ids) == gold["fact_count"], "V4 Gold fact_count mismatch")

    dispositions = {
        "matched": set(judgment["matched_gold_fact_ids"]),
        "missing": set(judgment["missing_gold_fact_ids"]),
        "ambiguous": set(judgment["ambiguous_gold_fact_ids"]),
        "not_judged": set(judgment["not_judged_gold_fact_ids"]),
        "standard_excluded": set(
            judgment.get("standard_excluded_gold_fact_ids", [])
        ),
    }
    seen: set[str] = set()
    for name, ids in dispositions.items():
        _require(not seen.intersection(ids), f"overlapping Gold disposition: {name}")
        seen.update(ids)
    _require(seen == set(gold_ids), "V4 judgment does not partition every Gold fact")
    if (
        revision_manifest is not None
        and "standard_excluded_gold_fact_ids" in revision_manifest
    ):
        _require(
            set(revision_manifest["standard_excluded_gold_fact_ids"])
            == dispositions["standard_excluded"],
            "standard-excluded facts differ from revision manifest",
        )

    records = public_records(run)
    for item in judgment["semantic_match_overrides"]:
        _require(
            item["gold_fact_id"] in dispositions["matched"],
            f"semantic override is not matched: {item['gold_fact_id']}",
        )
        validate_public_reference(item, records)

    issue_ids = []
    for item in judgment["non_penalizing_predictions"]:
        validate_public_reference(item, records)
        issue_ids.append(item["issue_id"])
    _require(
        len(issue_ids) == len(set(issue_ids)),
        "duplicate non-penalizing issue_id",
    )

    for item in judgment["unsupported_prediction_facts"]:
        validate_public_reference(item, records)

    counts = {
        "tp": len(dispositions["matched"]),
        "fp_unsupported": len(judgment["unsupported_prediction_facts"]),
        "fn": len(dispositions["missing"]),
        "ambiguous": len(dispositions["ambiguous"]),
        "not_judged": len(dispositions["not_judged"]),
        "standard_excluded": len(dispositions["standard_excluded"]),
    }
    independent_gpt_judgment = bool(judgment["independent_gpt_judgment"])
    return {
        "schema_version": "ai-reader-benchmark-evaluation-v4",
        "benchmark_version": judgment.get(
            "effective_benchmark_version", judgment["benchmark_version"]
        ),
        "paper_index": judgment["paper_index"],
        "formal_status": (
            "deterministic_v4_with_independent_gpt_judgment"
            if independent_gpt_judgment
            else "deterministic_v4_no_independent_gpt_judgment"
        ),
        "model_rerun": judgment["model_rerun"],
        "independent_gpt_judgment": independent_gpt_judgment,
        "judge_model": judgment.get("judge_model"),
        "test_role": judgment.get("test_role", "benchmark"),
        "source_gold_fact_count": gold["fact_count"],
        "scored_gold_fact_count": (
            gold["fact_count"] - counts["standard_excluded"]
        ),
        "content_counts": counts,
        "content_scores": scores(
            counts["tp"], counts["fp_unsupported"], counts["fn"]
        ),
        "projection_eligibility": judgment["projection_eligibility"],
        "strict_owner_misbinding_count": judgment[
            "strict_owner_misbinding_count"
        ],
        "semantic_match_override_count": len(
            judgment["semantic_match_overrides"]
        ),
        "non_penalizing_diagnostic_count": len(
            judgment["non_penalizing_predictions"]
        ),
        "remaining_missing_gold_fact_ids": sorted(dispositions["missing"]),
        "standard_excluded_gold_fact_ids": sorted(
            dispositions["standard_excluded"]
        ),
        "standard_revision_manifest_path": revision_path_value,
        "remaining_unsupported_prediction_facts": judgment[
            "unsupported_prediction_facts"
        ],
        "limits": [
            f"One frozen paper-{judgment['paper_index']:02d} run only.",
            *(
                [f"Independent judgment performed by {judgment.get('judge_model') or 'GPT'}."]
                if independent_gpt_judgment
                else ["No independent GPT judgment was performed."]
            ),
            "The result does not establish multi-paper generalization or run stability.",
            *(
                [
                    "This is a retrospective random test on a historical "
                    "development paper, not an unseen holdout."
                ]
                if judgment.get("test_role") == "retrospective_random_test"
                else []
            ),
            *(
                [
                    "The scoring scope was revised after prediction; the "
                    "revised score is a post-hoc standard correction."
                ]
                if revision_manifest is not None
                else []
            ),
        ],
    }


def pct(value: float | None) -> str:
    return "NA" if value is None else f"{100 * value:.1f}%"


def render_report(result: dict[str, Any]) -> str:
    counts = result["content_counts"]
    content_scores = result["content_scores"]
    missing_ids = result["remaining_missing_gold_fact_ids"]
    unsupported = result["remaining_unsupported_prediction_facts"]
    missing_summary = ", ".join(missing_ids) if missing_ids else "none"
    unsupported_summary = (
        str(len(unsupported)) if unsupported else "none"
    )
    paper_label = f"paper-{result['paper_index']:02d}"
    run_description = (
        "The newly generated frozen public result"
        if result["model_rerun"]
        else "The existing frozen public result"
    )
    independent_gpt_judgment = bool(result["independent_gpt_judgment"])
    judge_model = result.get("judge_model") or "independent GPT judge"
    lines = [
        f"# AI Reader Benchmark V4 — deterministic {paper_label} evaluation",
        "",
        f"{run_description} was evaluated under the V4 launch-semantic "
        + (
            f"standard with independent {judge_model} verification."
            if independent_gpt_judgment
            else "standard. No independent GPT judge was used."
        ),
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Source Gold facts | "
        f"{result.get('source_gold_fact_count', result['scored_gold_fact_count'])} |",
        f"| Scored Gold facts | {result['scored_gold_fact_count']} |",
        f"| TP | {counts['tp']} |",
        f"| FP unsupported | {counts['fp_unsupported']} |",
        f"| FN | {counts['fn']} |",
        f"| Standard-excluded source facts | "
        f"{counts.get('standard_excluded', 0)} |",
        f"| Precision | {pct(content_scores['precision'])} |",
        f"| Recall | {pct(content_scores['recall'])} |",
        f"| F1 | {pct(content_scores['f1'])} |",
        f"| Ineligible contexts | "
        f"{result['projection_eligibility']['unique_ineligible_contexts']} |",
        f"| Strict owner misbindings | "
        f"{result['strict_owner_misbinding_count']} |",
        "",
        "## Deterministic audit",
        "",
        f"- Cross-field or relaxed semantic matches: "
        f"{result['semantic_match_override_count']}.",
        f"- Non-penalizing quality diagnostics: "
        f"{result['non_penalizing_diagnostic_count']}.",
        f"- Remaining unsupported facts: {unsupported_summary}.",
        f"- Remaining missing launch-core facts: {missing_summary}.",
        f"- Standard-excluded source facts: "
        f"{', '.join(result.get('standard_excluded_gold_fact_ids', [])) or 'none'}.",
        "",
        "## Limits",
        "",
        "- One frozen paper only.",
        *(
            [f"- Independent judge: {judge_model}."]
            if independent_gpt_judgment
            else ["- No independent GPT judgment."]
        ),
        "- No claim of multi-paper generalization or run-to-run stability.",
        "",
    ]
    if result.get("standard_revision_manifest_path"):
        lines[-1:-1] = [
            "- The scoring scope was revised after prediction; this is a "
            "post-hoc standard correction, not a newly frozen holdout result.",
        ]
    if result.get("test_role") == "retrospective_random_test":
        lines[-1:-1] = [
            f"- {paper_label} is a historical development paper; this retrospective "
            "random test is not an unseen holdout.",
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--judgment", type=Path, default=DEFAULT_JUDGMENT)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_OUTPUT_JSON)
    parser.add_argument("--output-md", type=Path, default=DEFAULT_OUTPUT_MD)
    args = parser.parse_args()

    judgment = read_json(args.judgment)
    run_path = REPO_ROOT / judgment["prediction_path"]
    result = validate_and_summarize(
        read_json(args.gold),
        judgment,
        read_json(run_path),
        gold_path=args.gold,
        run_path=run_path,
    )
    args.output_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.output_md.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
