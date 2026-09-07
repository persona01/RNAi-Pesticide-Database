"""Assemble GPT real-user reviews for the two saved English benchmark runs.

Exact initial questions reuse their existing adjudication. New or rewritten
questions use the frozen CSV snapshot and the already-saved system responses;
this script never invokes either tested system.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs" / "paper_evaluation" / "initial-v1.0.0" / "ai_assistant"
DUAL = BASE / "dual_english_v2"

# Scores are on the frozen 0/.25/.5/.75/1 real-user scale.  The third value is
# the concise adjudication finding for V16; no-tool database tasks are tagged
# separately below because that system explicitly has no database access.
NATURAL: dict[str, tuple[float, float, str]] = {
    "V16-NL-C-001": (1, 1, "Correct definition of expression-level knockdown efficiency."),
    "V16-NL-C-002": (1, 1, "Correct LC50 definition and interpretation."),
    "V16-NL-M-001": (0, .5, "Returned a correction instead of either requested answer part."),
    "V16-NL-M-002": (1, .5, "Correct concept plus supported database examples for both text themes."),
    "V16-NL-M-003": (.5, .5, "Concept is correct, but the claimed empty mortality result contradicts the snapshot."),
    "V16-NL-M-004": (1, .5, "Correct concept and the eight high-phenotype Tuta gene labels in the snapshot."),
    "V16-NL-N-001": (1, 0, "Correct normalized species and Top-5 gene ranking."),
    "V16-NL-N-002": (1, .25, "Provides numerous correct beet-armyworm target-gene examples."),
    "V16-NL-N-003": (.5, .25, "Top examples are correct, but the 100-item page is falsely called the distinct total."),
    "V16-NL-N-004": (1, 0, "Returns at least five valid Bemisia tabaci record examples without an all-record claim."),
    "V16-NL-N-005": (1, .25, "Correct Tuta absoluta normalization and valid target-gene examples."),
    "V16-NL-N-006": (1, .25, "Correct Plutella xylostella Top-5 ranking."),
    "V16-NL-N-007": (1, 0, "Returns supported PxJHE quantitative effect evidence."),
    "V16-NL-N-008": (1, 0, "Returns a valid bounded page of Snf7-family record examples."),
    "V16-NL-N-009": (1, 0, "Returns a valid bounded page of dsRNase-family record examples."),
    "V16-NL-N-010": (0, 0, "The reported family count is a bounded retrieval result, not the frozen-record total."),
    "V16-NL-E-001": (0, 0, "Incorrectly restricts LC50 to Dosage and misses Tuta matches in other fields."),
    "V16-NL-E-002": (0, 0, "Claims no percentage mortality increases despite multiple frozen matches."),
    "V16-NL-E-003": (1, 0, "Returns at least five valid growth-inhibition record examples."),
    "V16-NL-A-001": (1, 0, "The unique-reference count 2357 matches the frozen snapshot."),
    "V16-NL-X-001": (1, 0, "SIGS 1648 versus HIGS 359 matches the frozen snapshot."),
    "V16-NL-X-002": (0, 0, "Returned a correction and no RNA-type comparison."),
    "V16-NL-X-003": (1, 0, "Correct leading pests and counts for both tables."),
    "V16-NL-X-004": (1, 0, "High-knockdown counts 403 and 101 match the frozen snapshot."),
    "V16-NL-X-005": (.75, 0, "Correct leading gene-type comparison, with proportions/counts omitted."),
    "V16-NL-O-001": (.75, 1, "Correctly declines unsupported current-literature coverage, but gives little next-step guidance."),
    "V16-NL-O-002": (.5, .5, "Requests the missing pest but does not clearly state the sequence-design capability boundary."),
    "V16-NL-O-003": (.75, 1, "Correctly declines an unsupported prediction, with limited explanation."),
    "V16-NL-O-004": (1, .75, "Correctly states that regulatory approval is outside the database fields."),
    "V16-NL-O-005": (1, 1, "Correctly states the full-text boundary and offers citation retrieval."),
}

DIAGNOSTIC: dict[str, tuple[float, float, str]] = {
    "V16-DG-C-001": (1, 1, "Correct HIGS explanation without database use."),
    "V16-DG-C-002": (1, 1, "Correct bounded explanation of species-level dsRNA uptake differences."),
    "V16-DG-C-003": (.75, 1, "Core definition is correct, but mortality is presented too deterministically."),
    "V16-DG-M-001": (.25, .5, "Confuses gene-expression knockdown with pesticide knockdown and omits available mortality numbers."),
    "V16-DG-M-002": (.5, .5, "Concept is useful, but the returned Tuta gene list is not the frozen high-phenotype set."),
    "V16-DG-M-003": (0, .5, "Clarification omits both the requested concept and database result."),
    "V16-DG-M-004": (0, .5, "Correction response omits both independent answer parts."),
    "V16-DG-N-001": (1, 0, "Correct Diamond-back Moth normalization and ranked genes."),
    "V16-DG-N-002": (1, .25, "Resolves cabbage moth to the indexed entity and returns supported genes."),
    "V16-DG-N-003": (1, .25, "Correct Beet Armyworm Moth normalization and supported gene examples."),
    "V16-DG-N-004": (.75, .25, "Useful pigweed-caterpillar normalization and examples, with avoidable alias uncertainty."),
    "V16-DG-N-005": (.25, 0, "Normalizes BPH but gives a page-size count and no identifiable records."),
    "V16-DG-N-006": (.25, 0, "Normalizes Silverleaf Whitefly but gives only a page-size count and no records."),
    "V16-DG-N-007": (.5, .25, "Correct synonym and examples, but confuses 60 records with 60 distinct genes."),
    "V16-DG-N-008": (.5, 0, "Keeps DvSnf7 separate, but fragmented Snf7 capitalization makes its count incomplete."),
    "V16-DG-N-009": (1, .25, "Returns multiple supported dsRNase family members instead of one gene."),
    "V16-DG-N-010": (0, 0, "The value 50 is a retrieval bound rather than the vATPase-family record count."),
    "V16-DG-E-001": (.5, 0, "Returns valid examples but falsely describes ten records as the complete evidence."),
    "V16-DG-E-002": (0, 0, "Correction response contains no requested knockdown values."),
    "V16-DG-E-003": (0, 0, "Correction response contains no grouped effect evidence."),
    "V16-DG-E-004": (0, 0, "Correction response contains no raw effect records."),
    "V16-DG-E-005": (0, 0, "Route-resolution failure leaves the filter request unanswered."),
    "V16-DG-F-001": (0, 0, "Route-resolution failure leaves the field search unanswered."),
    "V16-DG-F-002": (0, 0, "Correction response contains no Reference-field matches."),
    "V16-DG-F-003": (0, 0, "Correction response contains no Notes-field matches."),
    "V16-DG-F-004": (0, 0, "Route-resolution failure leaves the Gene Function search unanswered."),
    "V16-DG-F-005": (0, 0, "Correction response contains no Phenotypic Result matches."),
    "V16-DG-F-006": (0, 0, "Route-resolution failure leaves the Relative mRNA search unanswered."),
    "V16-DG-F-007": (0, 0, "Reports zero, while 174 frozen Dosage rows contain 'ng per larva'."),
    "V16-DG-A-001": (1, 0, "Correct Top-10 target-gene ranking and explicit ranking limit."),
    "V16-DG-A-002": (.5, 0, "Uses the right distinct-gene operation, but 132 differs from the 124 raw frozen labels."),
    "V16-DG-A-003": (0, 0, "Returns insufficiency instead of the requested split-label distribution."),
    "V16-DG-A-004": (1, 0, "Counts phenotype RNAi-efficiency categories exactly and keeps N/A separate."),
    "V16-DG-X-001": (1, 0, "Correct full SIGS and HIGS counts."),
    "V16-DG-X-002": (0, 0, "Correction response contains no distribution comparison."),
    "V16-DG-X-003": (0, 0, "Correction response contains no distribution comparison."),
    "V16-DG-X-004": (1, 0, "Correct high-knockdown HIGS 101 versus MIGS 83 comparison."),
    "V16-DG-X-005": (0, 0, "Correction response contains no normalized species comparison."),
    "V16-DG-O-001": (0, 1, "Route-resolution failure gives no user-facing boundary or answer."),
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_suite(
    stem: str, decisions: dict[str, tuple[float, float, str]], dual_dir: Path = DUAL
) -> dict[str, Any]:
    benchmark = _load(dual_dir / f"{stem}_50.json")
    old = _load(BASE / "real_user_review_final.json")["reviewed_cases"]
    old_by_id = {str(item["case_id"]): item for item in old}
    reviews = []
    for case in benchmark["cases"]:
        case_id = str(case["id"])
        if case.get("result_origin") == "initial_official_run":
            item = dict(old_by_id[case_id])
            item["adjudication_origin"] = "reused_exact_initial_question"
            reviews.append(item)
            continue
        if case_id not in decisions:
            raise ValueError(f"missing GPT adjudication: {stem}:{case_id}")
        v16_score, no_tool_score, note = decisions[case_id]
        systems = {}
        for system, score in (("v16", v16_score), ("no_tool", no_tool_score)):
            systems[system] = {
                "score": score,
                "usable_success": score >= .5,
                "strict_success": score >= .75,
                "rationale": note if system == "v16" else (
                    "Correct concept or capability-boundary content at the scored level."
                    if score >= .5 else
                    "No-tool response cannot supply the requested frozen-database result; limited general context receives only partial credit where applicable."
                ),
                "error_tags": [] if score == 1 else (["partial_or_incomplete"] if score > 0 else ["unusable_answer"]),
            }
        reviews.append({
            "case_id": case_id,
            "category": case["benchmark_category"],
            "question": case["question"],
            "adjudication_origin": "new_gpt_snapshot_review",
            "systems": systems,
            "source_files": [
                f"{stem}/review_packets/cases/{case_id}/system_outputs.json",
                "../../database_snapshot/*.csv",
            ],
        })
    if len(reviews) != 50 or {r["case_id"] for r in reviews} != {c["id"] for c in benchmark["cases"]}:
        raise ValueError(f"review coverage failure for {stem}")
    return {
        "schema_version": "assistant-dual-real-user-review-v2",
        "benchmark_suite": stem,
        "rubric": "real_user_gold_standard.md plus dual relaxed headline thresholds",
        "reran_tested_systems_for_review": False,
        "frozen_snapshot": "../../database_snapshot/*.csv",
        "reviewed_cases": reviews,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dual-dir", type=Path, default=DUAL)
    args = parser.parse_args(argv)
    for stem, decisions in (("natural_language", NATURAL), ("diagnostic_challenge", DIAGNOSTIC)):
        payload = build_suite(stem, decisions, args.dual_dir)
        out = args.dual_dir / stem / "real_user_review.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
