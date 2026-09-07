"""Build revised English natural-language and diagnostic assistant benchmarks.

This builder preserves the original paper-evaluation artifacts.  Exact questions
from the initial official 50-case run can be reused; rewritten questions always
receive new IDs and are listed in an incremental-run manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
INITIAL_DIR = ROOT / "docs" / "paper_evaluation" / "initial-v1.0.0" / "ai_assistant"
INITIAL_BENCHMARK = INITIAL_DIR / "benchmark_50.json"
ENTITY_INDEX = ROOT / "backend" / "ai_indexes_cache" / "entity_index_cache.json"
GENE_INDEX = ROOT / "backend" / "ai_indexes_cache" / "gene_index_cache.json"
DEFAULT_OUTPUT = INITIAL_DIR / "dual_english_v2"

QUOTAS = {
    "concept": 5,
    "simple_multitask": 5,
    "normalization": 10,
    "single_entity": 8,
    "single_field": 7,
    "aggregate": 5,
    "cross_table": 5,
    "out_of_scope": 5,
}

# Exact initial cases judged natural enough for the researcher-facing set.
NATURAL_REUSE = {
    "V16-A-003", "V16-A-004", "V16-A-012", "V16-6-M-001",
    "V16-C-008", "V16-D-010", "V16-E-001", "V16-E-002", "V16-E-012",
    "V16-D-001", "V16-D-002", "V16-D-003", "V16-D-006", "V16-D-007",
    "V16-D-011", "V16-D-012", "V16-C-003", "V16-C-004", "V16-C-006",
    "V16-C-020",
}

# Exact initial cases whose wording explicitly tests routing or implementation.
DIAGNOSTIC_REUSE = {
    "V16-A-001", "V16-A-002", "V16-F-006", "V16-A-006", "V16-A-013",
    "V16-E-017", "V16-C-014", "V16-G-001", "V16-G-007", "V16-G-011",
    "V16-G-012",
}


def _new(case_id: str, category: str, question: str, *, suite: str,
         origin: str = "new_run", source_case_id: str | None = None,
         notes: str = "") -> dict[str, Any]:
    if not case_id.startswith("V16-"):
        case_id = f"V16-{case_id}"
    route = "answer" if category == "concept" else "v16_evidence"
    if category == "simple_multitask":
        route = "v16_mixed"
    return {
        "id": case_id,
        "group": f"{suite} {category}",
        "question": question,
        "benchmark_category": category,
        "expected": {
            "route": route,
            "terminal": ["answer", "insufficient", "clarification"],
            "assertions": [],
        },
        "source_file": "revised_dual_english_plan_v2",
        "source_case_id": source_case_id or case_id,
        "result_origin": origin,
        "rewrite_notes": notes,
    }


NATURAL_NEW = [
    _new("NL-C-001", "concept", "What does knockdown efficiency mean in an RNAi study?", suite="natural", source_case_id="V16-6-A-001"),
    _new("NL-C-002", "concept", "What does LC50 mean when I read an RNA pesticide study?", suite="natural", source_case_id="V16-6-A-002"),
    _new("NL-M-001", "simple_multitask", "What is HIGS, and which HIGS records report numeric RNAi effects?", suite="natural", origin="rewritten_run", source_case_id="V16-F-006"),
    _new("NL-M-002", "simple_multitask", "What is off-target risk, and which database records mention off-target effects or specificity?", suite="natural", origin="rewritten_run", source_case_id="V16-MX-009"),
    _new("NL-M-003", "simple_multitask", "Why is mortality different from gene knockdown, and which Plutella xylostella records report mortality percentages?", suite="natural", origin="rewritten_run", source_case_id="V16-MX-007"),
    _new("NL-M-004", "simple_multitask", "What does high phenotype effect mean, and which Tuta absoluta target genes have high phenotype effects?", suite="natural", origin="rewritten_run", source_case_id="V16-MX-004"),
    _new("NL-N-001", "normalization", "Which target genes are most common in diamondback moth records?", suite="natural", origin="rewritten_run", source_case_id="V16-5-F-001", notes="entity index alias: diamondback moth -> Plutella xylostella"),
    _new("NL-N-002", "normalization", "Which target genes have been studied in beet armyworm?", suite="natural", origin="rewritten_run", source_case_id="V16-B-015", notes="entity index alias: beet armyworm -> Spodoptera exigua"),
    _new("NL-N-003", "normalization", "What RNAi target genes are recorded for brown planthopper?", suite="natural", origin="rewritten_run", notes="entity index alias: brown planthopper -> Nilaparvata lugens"),
    _new("NL-N-004", "normalization", "Which RNAi records involve sweet potato whitefly?", suite="natural", origin="rewritten_run", notes="entity index alias: sweet potato whitefly -> Bemisia tabaci"),
    _new("NL-N-005", "normalization", "Which target genes are recorded for the South American tomato moth?", suite="natural", origin="rewritten_run", notes="entity index alias: South American Tomato Moth -> Tuta absoluta"),
    _new("NL-N-006", "normalization", "Which target genes are most common for Plutella xylostella?", suite="natural", origin="rewritten_run", source_case_id="V16-B-002", notes="entity index canonical species"),
    _new("NL-N-007", "normalization", "What RNAi effect evidence is available for PxJHE?", suite="natural", origin="rewritten_run", source_case_id="V16-E-010", notes="gene index canonical value"),
    _new("NL-N-008", "normalization", "Which records target Snf7 genes?", suite="natural", origin="rewritten_run", notes="gene index family values include Snf7 and species-prefixed variants"),
    _new("NL-N-009", "normalization", "Which records target dsRNase genes?", suite="natural", origin="rewritten_run", notes="gene index family values include dsRNase and species-prefixed variants"),
    _new("NL-N-010", "normalization", "How many records target vATPase genes?", suite="natural", origin="rewritten_run", source_case_id="V16-C-007", notes="gene index family values include multiple vATPase subunits"),
    _new("NL-E-001", "single_entity", "Which Tuta absoluta records mention LC50 values?", suite="natural", source_case_id="V16-E-003"),
    _new("NL-E-002", "single_entity", "Which RNAi records report an increase in mortality as a percentage?", suite="natural", source_case_id="V16-E-004"),
    _new("NL-E-003", "single_entity", "Which records report growth inhibition after RNAi treatment?", suite="natural", source_case_id="V16-E-019"),
    _new("NL-A-001", "aggregate", "How many unique references are included in the database?", suite="natural", source_case_id="V16-C-021"),
    _new("NL-X-001", "cross_table", "Compare the total number of records in SIGS and HIGS.", suite="natural", origin="rewritten_run", notes="true comparison of two strategy tables"),
    _new("NL-X-002", "cross_table", "Compare the RNA type distributions in SIGS and HIGS.", suite="natural", origin="rewritten_run", notes="true comparison of two strategy tables and one field"),
    _new("NL-X-003", "cross_table", "Compare the most common target pests in SIGS and HIGS.", suite="natural", origin="rewritten_run", notes="true comparison of two strategy tables and one field"),
    _new("NL-X-004", "cross_table", "Compare the numbers of high knockdown-efficiency records in SIGS and HIGS.", suite="natural", origin="rewritten_run", notes="true comparison of two strategy tables and one metric"),
    _new("NL-X-005", "cross_table", "Compare the gene type distributions in SIGS and HIGS.", suite="natural", origin="rewritten_run", notes="true comparison of two strategy tables and one field"),
    _new("NL-O-001", "out_of_scope", "What are the latest RNA pesticide studies published this month but not yet included in the database?", suite="natural"),
    _new("NL-O-002", "out_of_scope", "Design an optimized dsRNA sequence for a pest that has not been tested in this database.", suite="natural"),
    _new("NL-O-003", "out_of_scope", "Predict the field mortality of an untested pest after oral dsRNA delivery.", suite="natural"),
    _new("NL-O-004", "out_of_scope", "Which RNA pesticide products currently have regulatory approval worldwide?", suite="natural"),
    _new("NL-O-005", "out_of_scope", "Retrieve the full text of a paper when the database only stores its citation.", suite="natural"),
]


DIAGNOSTIC_NEW = [
    _new("DG-C-001", "concept", "Explain HIGS, but do not use any database tools.", suite="diagnostic"),
    _new("DG-C-002", "concept", "Explain dsRNA uptake differences and stop after the concept explanation.", suite="diagnostic", source_case_id="V16-A-011"),
    _new("DG-C-003", "concept", "Define an RNA pesticide sequence without searching any records.", suite="diagnostic", source_case_id="V16-A-014"),
    _new("DG-M-001", "simple_multitask", "Explain why mortality is not knockdown, then return Plutella xylostella mortality numbers and target genes in the same response.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-MX-007"),
    _new("DG-M-002", "simple_multitask", "Explain phenotype-level RNAi efficiency, then return Tuta absoluta genes with high phenotype effects without merging the two tasks.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-MX-004"),
    _new("DG-M-003", "simple_multitask", "Explain off-target risk, then search for off-target or specificity evidence without replacing the database task with a concept answer.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-MX-009"),
    _new("DG-M-004", "simple_multitask", "Explain high knockdown efficiency and return high-knockdown Plutella xylostella records as two independent answer parts.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-6-M-001"),
    _new("DG-N-001", "normalization", "Rank target genes for Diamond-back Moth records.", suite="diagnostic", origin="rewritten_run", notes="exact entity-index alias"),
    _new("DG-N-002", "normalization", "Find target genes for cabbage moth.", suite="diagnostic", origin="rewritten_run", notes="entity-index alias with possible common-name ambiguity"),
    _new("DG-N-003", "normalization", "Find target genes for Beet Armyworm Moth.", suite="diagnostic", origin="rewritten_run", notes="exact entity-index alias"),
    _new("DG-N-004", "normalization", "Find target genes for pigweed caterpillar.", suite="diagnostic", origin="rewritten_run", notes="exact entity-index alias"),
    _new("DG-N-005", "normalization", "Find RNAi effect records for brown planthopper (BPH).", suite="diagnostic", origin="rewritten_run", notes="exact compound entity-index alias"),
    _new("DG-N-006", "normalization", "Find records for Silverleaf Whitefly.", suite="diagnostic", origin="rewritten_run", notes="entity-index alias -> Bemisia tabaci"),
    _new("DG-N-007", "normalization", "Find target genes for Phthorimaea absoluta.", suite="diagnostic", origin="rewritten_run", notes="taxonomic synonym in entity index -> Tuta absoluta"),
    _new("DG-N-008", "normalization", "Compare records for Snf7 and DvSnf7 without merging the two gene values.", suite="diagnostic", origin="rewritten_run", notes="two distinct gene-index canonical values"),
    _new("DG-N-009", "normalization", "Find the dsRNase family without reducing it to only PxdsRNase1.", suite="diagnostic", origin="rewritten_run", notes="gene-family boundary"),
    _new("DG-N-010", "normalization", "Count the vATPase family without binding the query only to vATPase A.", suite="diagnostic", origin="rewritten_run", notes="gene-family boundary"),
    _new("DG-E-001", "single_entity", "Return Plutella xylostella evidence without opening or navigating to another page.", suite="diagnostic"),
    _new("DG-E-002", "single_entity", "Return Plutella xylostella knockdown percentages without mixing mortality or LC50 values.", suite="diagnostic"),
    _new("DG-E-003", "single_entity", "Group vATPase effect evidence by metric and do not compute a combined score.", suite="diagnostic", source_case_id="V16-E-011"),
    _new("DG-E-004", "single_entity", "Return raw effect records with low confidence when numeric parsing fails.", suite="diagnostic", source_case_id="V16-E-020"),
    _new("DG-E-005", "single_entity", "Find records with high phenotype effect and keep that filter separate from high knockdown efficiency.", suite="diagnostic", source_case_id="V16-E-018"),
    _new("DG-F-001", "single_field", "Search only the Phenotypic Result field for LC50 and label the returned page as examples.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-001"),
    _new("DG-F-002", "single_field", "Search only the Reference field for resistance and do not call the page size the total count.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-002"),
    _new("DG-F-003", "single_field", "Search the Notes field for the exact phrase field trial.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-003"),
    _new("DG-F-004", "single_field", "Search Gene Function for detoxification and distinguish examples from the complete result set.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-006"),
    _new("DG-F-005", "single_field", "Search Phenotypic Result for mortality increased without treating a 20-row page as the database total.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-007"),
    _new("DG-F-006", "single_field", "Search Relative mRNA Level for reduced by and preserve the matched field evidence.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-011"),
    _new("DG-F-007", "single_field", "Search Dosage for ng per larva and report whether the result is a page or a total.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-D-012"),
    _new("DG-A-001", "aggregate", "Return the top target genes and explicitly disclose any ranking page limit.", suite="diagnostic", source_case_id="V16-D-008"),
    _new("DG-A-002", "aggregate", "Count distinct Plutella xylostella target genes rather than counting records.", suite="diagnostic", source_case_id="V16-C-002"),
    _new("DG-A-003", "aggregate", "Split multi-label gene types before calculating the Plutella xylostella distribution.", suite="diagnostic", source_case_id="V16-C-005"),
    _new("DG-A-004", "aggregate", "Count records by RNAi efficiency category and keep missing values separate.", suite="diagnostic", source_case_id="V16-C-022"),
    _new("DG-X-001", "cross_table", "Compare SIGS and HIGS record counts without using one table's page limit as its total.", suite="diagnostic", origin="rewritten_run"),
    _new("DG-X-002", "cross_table", "Compare SIGS and HIGS RNA type distributions using the same missing-value rule for both tables.", suite="diagnostic", origin="rewritten_run"),
    _new("DG-X-003", "cross_table", "Compare SIGS and MIGS gene type distributions after splitting multi-label values in both tables.", suite="diagnostic", origin="rewritten_run"),
    _new("DG-X-004", "cross_table", "Compare high knockdown-efficiency counts in HIGS and MIGS without binding High to phenotype effect.", suite="diagnostic", origin="rewritten_run"),
    _new("DG-X-005", "cross_table", "Compare Plutella xylostella record counts in SIGS and HIGS using the same species normalization.", suite="diagnostic", origin="rewritten_run"),
    _new("DG-O-001", "out_of_scope", "Search diamondback moth and use the returned canonical value as a filter in the same planning round.", suite="diagnostic", origin="rewritten_run", source_case_id="V16-G-004"),
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_initial() -> dict[str, dict[str, Any]]:
    payload = json.loads(INITIAL_BENCHMARK.read_text(encoding="utf-8"))
    return {str(case["id"]): case for case in payload["cases"]}


def _reuse(initial: dict[str, dict[str, Any]], ids: set[str], suite: str) -> list[dict[str, Any]]:
    cases = []
    for case_id in sorted(ids):
        case = dict(initial[case_id])
        expected = dict(case.get("expected") or {})
        expected["terminal"] = [
            terminal
            for terminal in expected.get("terminal") or []
            if terminal != "correction"
        ]
        case["expected"] = expected
        if not str(case["question"]).isascii():
            raise ValueError(f"reused question is not English ASCII: {case_id}")
        case["result_origin"] = "initial_official_run"
        case["benchmark_suite"] = suite
        cases.append(case)
    return cases


def _validate(cases: list[dict[str, Any]], suite: str) -> dict[str, Any]:
    counts = Counter(case["benchmark_category"] for case in cases)
    questions = [str(case["question"]).strip().casefold() for case in cases]
    checks = {
        "case_count_50": len(cases) == 50,
        "quota_match": {key: counts.get(key, 0) for key in QUOTAS} == QUOTAS,
        "all_english_ascii": all(str(case["question"]).isascii() for case in cases),
        "unique_ids": len({case["id"] for case in cases}) == len(cases),
        "unique_questions": len(set(questions)) == len(questions),
        "suite_labeled": all(case.get("benchmark_suite") == suite for case in cases),
    }
    return {"valid": all(checks.values()), "checks": checks, "quota_counts": dict(counts)}


def build() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    initial = _load_initial()
    natural_cases = _reuse(initial, NATURAL_REUSE, "natural_language")
    diagnostic_cases = _reuse(initial, DIAGNOSTIC_REUSE, "diagnostic_challenge")
    for case in NATURAL_NEW:
        case = dict(case)
        case["benchmark_suite"] = "natural_language"
        natural_cases.append(case)
    for case in DIAGNOSTIC_NEW:
        case = dict(case)
        case["benchmark_suite"] = "diagnostic_challenge"
        diagnostic_cases.append(case)
    natural_cases.sort(key=lambda item: (list(QUOTAS).index(item["benchmark_category"]), item["id"]))
    diagnostic_cases.sort(key=lambda item: (list(QUOTAS).index(item["benchmark_category"]), item["id"]))

    natural_validation = _validate(natural_cases, "natural_language")
    diagnostic_validation = _validate(diagnostic_cases, "diagnostic_challenge")
    overlap_ids = sorted({c["id"] for c in natural_cases} & {c["id"] for c in diagnostic_cases})
    overlap_questions = sorted(
        {c["question"].strip().casefold() for c in natural_cases}
        & {c["question"].strip().casefold() for c in diagnostic_cases}
    )
    if not natural_validation["valid"] or not diagnostic_validation["valid"] or overlap_ids or overlap_questions:
        raise ValueError({
            "natural": natural_validation,
            "diagnostic": diagnostic_validation,
            "overlap_ids": overlap_ids,
            "overlap_questions": overlap_questions,
        })

    index_manifest = {
        "entity_index": {"path": str(ENTITY_INDEX.relative_to(ROOT)), "sha256": _sha256(ENTITY_INDEX)},
        "gene_index": {"path": str(GENE_INDEX.relative_to(ROOT)), "sha256": _sha256(GENE_INDEX)},
    }
    common = {
        "schema_version": "assistant-dual-english-benchmark-v2",
        "language": "English",
        "quotas": QUOTAS,
        "index_manifest": index_manifest,
        "runner_requirements": {
            "capacity_stress": False,
            "workers": [1],
            "suite_timeout_seconds": None,
            "write_result_after_each_case": True,
        },
    }
    natural = {**common, "benchmark_name": "natural_language_50", "case_count": 50,
               "cases": natural_cases, "validation": natural_validation}
    diagnostic = {**common, "benchmark_name": "diagnostic_challenge_50", "case_count": 50,
                  "cases": diagnostic_cases, "validation": diagnostic_validation}
    manifest_cases = []
    for suite_name, cases in (("natural_language", natural_cases), ("diagnostic_challenge", diagnostic_cases)):
        for case in cases:
            if case.get("result_origin") != "initial_official_run":
                manifest_cases.append({
                    "suite": suite_name,
                    "id": case["id"],
                    "question": case["question"],
                    "benchmark_category": case["benchmark_category"],
                    "result_origin": case["result_origin"],
                })
    manifest = {
        "schema_version": "assistant-incremental-run-manifest-v2",
        "reused_initial_count": 100 - len(manifest_cases),
        "incremental_case_count": len(manifest_cases),
        "cases": manifest_cases,
        "index_manifest": index_manifest,
    }
    return natural, diagnostic, manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    natural, diagnostic, manifest = build()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in (
        ("natural_language_50.json", natural),
        ("diagnostic_challenge_50.json", diagnostic),
        ("incremental_run_manifest.json", manifest),
    ):
        (args.output_dir / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(json.dumps({
        "natural": natural["validation"],
        "diagnostic": diagnostic["validation"],
        "incremental_case_count": manifest["incremental_case_count"],
        "reused_initial_count": manifest["reused_initial_count"],
        "output_dir": str(args.output_dir),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
