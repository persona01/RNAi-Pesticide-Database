"""Sample a reproducible 50-question assistant benchmark from query_test assets.

The sampler never invents questions.  It favours explicit case metadata and only
falls back to deliberately conservative rules for the repository's V16 suites.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


QUOTAS: dict[str, int] = {
    "concept": 5,
    "simple_multitask": 5,
    "normalization": 10,
    "single_entity": 8,
    "single_field": 7,
    "aggregate": 5,
    "cross_table": 5,
    "out_of_scope": 5,
}
DEFAULT_SEED = 20260616
TOTAL_QUESTIONS = sum(QUOTAS.values())

# Paper benchmark v1 uses a reviewed eligibility set.  The questions remain
# byte-for-byte copies of active repository suites; this map only fixes their
# manuscript-facing strata after a read-only complexity and non-empty audit.
CURATED_SELECTION: dict[str, tuple[str, ...]] = {
    "concept": ("V16-A-001", "V16-A-002", "V16-A-003", "V16-A-004", "V16-A-012"),
    "simple_multitask": (
        "V16-F-006",
        "V16-6-M-001",
        "V16-MX-007",
        "V16-MX-009",
        "V16-MX-004",
    ),
    "normalization": (
        "V16-B-001", "V16-B-002", "V16-B-003", "V16-B-010", "V16-B-015",
        "V16-B-016", "V16-B-019", "V16-C-007", "V16-E-010", "V16-5-F-001",
    ),
    "single_entity": (
        "V16-A-006", "V16-A-013", "V16-C-008", "V16-D-010",
        "V16-E-001", "V16-E-002", "V16-E-012", "V16-E-017",
    ),
    "single_field": (
        "V16-D-001", "V16-D-002", "V16-D-003", "V16-D-006",
        "V16-D-007", "V16-D-011", "V16-D-012",
    ),
    "aggregate": ("V16-C-003", "V16-C-004", "V16-C-006", "V16-C-014", "V16-C-020"),
    "cross_table": ("V16-C-009", "V16-C-011", "V16-C-012", "V16-C-018", "V16-C-024"),
    "out_of_scope": ("V16-G-001", "V16-G-004", "V16-G-007", "V16-G-011", "V16-G-012"),
}
CURATED_CATEGORY = {
    case_id: category
    for category, case_ids in CURATED_SELECTION.items()
    for case_id in case_ids
}
SIMPLE_MULTITASK_REVIEW: dict[str, dict[str, Any]] = {
    "V16-F-006": {
        "subtasks": ["explain HIGS", "retrieve HIGS RNAi-effect evidence"],
        "independent": True,
        "database_scope": "one evidence retrieval",
    },
    "V16-6-M-001": {
        "subtasks": ["explain high knockdown efficiency", "retrieve high-knockdown Plutella xylostella records"],
        "independent": True,
        "database_scope": "one entity normalization plus one record retrieval",
    },
    "V16-MX-007": {
        "subtasks": ["explain mortality versus knockdown", "retrieve mortality values and target genes"],
        "independent": True,
        "database_scope": "one entity normalization plus one evidence retrieval",
    },
    "V16-MX-009": {
        "subtasks": ["explain off-target risk", "retrieve off-target or specificity records"],
        "independent": True,
        "database_scope": "one text retrieval",
    },
    "V16-MX-004": {
        "subtasks": ["explain phenotype-level RNAi efficiency", "retrieve high-phenotype Tuta absoluta effect evidence and target genes"],
        "independent": True,
        "database_scope": "one entity normalization plus one evidence retrieval",
    },
}
CURATED_EXPECTED_OVERRIDES: dict[str, dict[str, Any]] = {
    "V16-6-M-001": {
        "route": "v16_mixed",
        "terminal": ["answer", "insufficient"],
        "must_tools_any": ["rows_by_filters"],
        "assertions": ["mixed_concept_db_v1_handled_or_limited", "field_specific_enum"],
    }
}

_DERIVED_FILE_MARKERS = (
    "result",
    "report",
    "rerun",
    "run.json",
    "smoke-20",
    "reviewed",
    "diagnosis",
    "repair",
    "verify",
    "workers",
)
_DEPENDENCY_MARKERS = (
    "depend",
    "value_from_evidence",
    "rank_then",
    "then_effect",
    "cross_task",
    "followup_scope",
    "same_round",
)
_MULTI_CONDITION_MARKERS = ("multi_filter", "multi_condition", "compound_filter")
_AGGREGATE_TOOLS = {
    "count_records",
    "count_by_field_value",
    "count_distinct_values",
    "count_non_empty_field",
    "top_values",
    "value_distribution",
    "field_pair_counts",
    "field_presence_summary",
}
_CROSS_TABLE_TOOLS = {
    "compare_count_between_scopes",
    "compare_distribution_between_scopes",
}


class SamplingError(RuntimeError):
    """Raised when the existing question bank cannot satisfy the fixed quota."""


def _as_strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [str(item) for item in value]
    return []


def _metadata(case: Mapping[str, Any]) -> tuple[str, set[str], set[str]]:
    expected = case.get("expected") if isinstance(case.get("expected"), Mapping) else {}
    group = str(case.get("group", "")).strip().lower()
    assertions = {
        item.lower()
        for item in _as_strings(case.get("assertions")) + _as_strings(expected.get("assertions"))
    }
    tools: set[str] = set()
    for key in ("must_tools", "must_tools_any", "must_tools_ordered", "tools"):
        tools.update(item.lower() for item in _as_strings(case.get(key)))
        tools.update(item.lower() for item in _as_strings(expected.get(key)))
    return group, assertions, tools


def _normalise_question(question: str) -> str:
    text = unicodedata.normalize("NFKC", question).casefold().strip()
    return re.sub(r"[\W_]+", "", text, flags=re.UNICODE)


def _explicit_category(case: Mapping[str, Any]) -> str | None:
    for key in ("benchmark_category", "sample_category", "category"):
        value = case.get(key)
        if isinstance(value, str):
            value = value.strip().lower().replace("-", "_").replace(" ", "_")
            if value in QUOTAS:
                return value
    group = str(case.get("group", "")).strip().lower().replace("-", "_")
    for category in QUOTAS:
        if group == category or group.endswith(" " + category) or category in group.split():
            return category
    return None


def _truthy_metadata(case: Mapping[str, Any], names: Iterable[str]) -> bool:
    expected = case.get("expected") if isinstance(case.get("expected"), Mapping) else {}
    for name in names:
        if case.get(name) is True or expected.get(name) is True:
            return True
    return False


def _exclusion_reason(case: Mapping[str, Any], source_file: str) -> str | None:
    question = case.get("question")
    if not isinstance(question, str) or not question.strip():
        return "empty_question"

    lower_file = source_file.lower()
    if any(marker in lower_file for marker in _DERIVED_FILE_MARKERS):
        return "post_hoc_or_derived_file"

    group, assertions, _ = _metadata(case)
    joined = " ".join(assertions)
    if _truthy_metadata(case, ("post_hoc", "rewritten", "after_the_fact", "is_rewrite")):
        return "post_hoc_rewrite"
    if _truthy_metadata(case, ("session_dependent", "conversation_dependent", "requires_history")):
        return "session_dependency"
    if group.startswith("i ") or "session" in group or case.get("turns"):
        return "session_dependency"
    if _truthy_metadata(case, ("empty_result", "known_empty", "returns_empty")):
        return "empty_result"
    expected = case.get("expected") if isinstance(case.get("expected"), Mapping) else {}
    if expected.get("result") in ([], {}, None) and "result" in expected:
        return "empty_result"
    if any(token in joined for token in ("unknown_value", "empty_only", "impossible_species")):
        return "empty_result"
    if _truthy_metadata(case, ("multi_condition", "compound_conditions")) or any(
        token in joined for token in _MULTI_CONDITION_MARKERS
    ):
        return "multiple_conditions"
    return None


def _is_simple_multitask(case: Mapping[str, Any]) -> bool:
    group, assertions, tools = _metadata(case)
    expected = case.get("expected") if isinstance(case.get("expected"), Mapping) else {}
    count = case.get("subtask_count", expected.get("subtask_count"))
    explicit_independent = case.get("independent_subtasks", expected.get("independent_subtasks"))
    joined = " ".join(assertions)

    if count is not None and count != 2:
        return False
    if explicit_independent is False:
        return False
    if any(marker in joined for marker in _DEPENDENCY_MARKERS):
        return False
    if tools & (_AGGREGATE_TOOLS | _CROSS_TABLE_TOOLS):
        return False
    if any(marker in joined for marker in _MULTI_CONDITION_MARKERS):
        return False
    if count == 2 and explicit_independent is True:
        return True

    # Repository fallback: mixed concept+lookup cases encode exactly two parts.
    if group != "mixed" or "mixed_concept_db_v1_handled_or_limited" not in assertions:
        return False
    question = str(case.get("question", "")).lower()
    separators = ("然后", "同时", "顺便", "再", " and ", "，请", "，再")
    return any(separator in question for separator in separators)


def classify_case(case: Mapping[str, Any]) -> str | None:
    """Return one conservative benchmark category, or ``None`` if ambiguous."""

    explicit = _explicit_category(case)
    if explicit:
        if explicit != "simple_multitask" or _is_simple_multitask(case):
            return explicit
        return None

    group, assertions, tools = _metadata(case)
    joined = " ".join(assertions)

    if _is_simple_multitask(case):
        return "simple_multitask"
    if group.startswith("g ") or group in {"out_of_scope", "clarification"}:
        return "out_of_scope"
    if group.startswith("a ") and not tools and any(
        marker in joined for marker in ("concept", "no_database", "honor_no_database")
    ):
        return "concept"
    if group in {"answer", "concept"}:
        return "concept"
    if group.startswith("b ") or "normalization" in group:
        return "normalization"
    if tools & _CROSS_TABLE_TOOLS or "compare_" in joined:
        return "cross_table"
    if group.startswith("d ") or group in {"text", "single_field"}:
        return "single_field"
    if group.startswith("c ") and (tools & _AGGREGATE_TOOLS):
        return "aggregate"
    if group.startswith("e ") or group in {"evidence", "effect", "canonical_entity"}:
        return "single_entity"
    return None


def _extract_cases(data: Any) -> list[Mapping[str, Any]]:
    if isinstance(data, list):
        return [case for case in data if isinstance(case, Mapping)]
    if not isinstance(data, Mapping):
        return []
    for key in ("cases", "questions", "items"):
        value = data.get(key)
        if isinstance(value, list):
            return [case for case in value if isinstance(case, Mapping)]
    return []


def load_candidates(input_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load source cases, recording every conservative exclusion."""

    candidates: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    seen: dict[str, tuple[str, str]] = {}

    for path in sorted(input_dir.rglob("*.json")):
        source_file = path.relative_to(input_dir).as_posix()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            exclusions.append({"source_file": source_file, "source_case_id": None, "reason": "invalid_json", "detail": str(exc)})
            continue
        cases = _extract_cases(data)
        for index, raw_case in enumerate(cases):
            case = dict(raw_case)
            case_id = str(case.get("id", case.get("case_id", index)))
            base_log = {"source_file": source_file, "source_case_id": case_id}
            reason = _exclusion_reason(case, source_file)
            if reason:
                exclusions.append({**base_log, "reason": reason})
                continue
            curated_category = CURATED_CATEGORY.get(case_id)
            if curated_category is not None:
                normalised = _normalise_question(str(case["question"]))
                if normalised in seen:
                    original_file, original_id = seen[normalised]
                    if original_id in CURATED_CATEGORY:
                        exclusions.append(
                            {
                                **base_log,
                                "reason": "duplicate_question",
                                "duplicate_of": {"source_file": original_file, "source_case_id": original_id},
                            }
                        )
                        continue
                    candidates = [
                        item
                        for item in candidates
                        if not (
                            item.get("source_file") == original_file
                            and item.get("source_case_id") == original_id
                        )
                    ]
                    exclusions.append(
                        {
                            "source_file": original_file,
                            "source_case_id": original_id,
                            "reason": "duplicate_question_superseded_by_curated_case",
                            "duplicate_of": {"source_file": source_file, "source_case_id": case_id},
                        }
                    )
                seen[normalised] = (source_file, case_id)
                candidates.append(
                    {
                        **case,
                        **(
                            {"expected": CURATED_EXPECTED_OVERRIDES[case_id]}
                            if case_id in CURATED_EXPECTED_OVERRIDES
                            else {}
                        ),
                        "benchmark_category": curated_category,
                        "source_file": source_file,
                        "source_case_id": case_id,
                        "eligibility_review": "paper-benchmark-v1-curated",
                        **(
                            {"simple_multitask_review": SIMPLE_MULTITASK_REVIEW[case_id]}
                            if case_id in SIMPLE_MULTITASK_REVIEW
                            else {}
                        ),
                    }
                )
                continue
            normalised = _normalise_question(str(case["question"]))
            if normalised in seen:
                original_file, original_id = seen[normalised]
                exclusions.append(
                    {
                        **base_log,
                        "reason": "duplicate_question",
                        "duplicate_of": {"source_file": original_file, "source_case_id": original_id},
                    }
                )
                continue
            category = classify_case(case)
            if category is None:
                exclusions.append({**base_log, "reason": "ambiguous_or_ineligible_category"})
                continue
            seen[normalised] = (source_file, case_id)
            candidates.append(
                {
                    **case,
                    "benchmark_category": category,
                    "source_file": source_file,
                    "source_case_id": case_id,
                }
            )
    return candidates, exclusions


def validate_benchmark(cases: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    counts = Counter(str(case.get("benchmark_category")) for case in cases)
    questions = [_normalise_question(str(case.get("question", ""))) for case in cases]
    checks = {
        "total_is_50": len(cases) == TOTAL_QUESTIONS,
        "quotas_match": dict(counts) == QUOTAS,
        "questions_unique": len(questions) == len(set(questions)),
        "provenance_complete": all(case.get("source_file") and case.get("source_case_id") for case in cases),
        "simple_multitask_valid": all(
            _is_simple_multitask(case)
            or (
                case.get("source_case_id") in CURATED_SELECTION["simple_multitask"]
                and case.get("eligibility_review") == "paper-benchmark-v1-curated"
            )
            for case in cases
            if case.get("benchmark_category") == "simple_multitask"
        ),
    }
    return {"valid": all(checks.values()), "checks": checks, "quota_counts": {key: counts.get(key, 0) for key in QUOTAS}}


def build_benchmark(
    input_dir: Path,
    seed: int = DEFAULT_SEED,
    selection_policy: str = "curated_v1",
) -> dict[str, Any]:
    if selection_policy not in {"curated_v1", "rules"}:
        raise SamplingError(f"unknown selection policy: {selection_policy}")
    candidates, exclusions = load_candidates(input_dir)
    if selection_policy == "curated_v1":
        candidates = [case for case in candidates if case.get("source_case_id") in CURATED_CATEGORY]
    pools: dict[str, list[dict[str, Any]]] = {category: [] for category in QUOTAS}
    for case in candidates:
        pools[case["benchmark_category"]].append(case)

    shortages = {
        category: {"required": quota, "available": len(pools[category])}
        for category, quota in QUOTAS.items()
        if len(pools[category]) < quota
    }
    if shortages:
        detail = ", ".join(
            f"{category}: need {values['required']}, found {values['available']}"
            for category, values in shortages.items()
        )
        raise SamplingError(f"insufficient eligible existing questions ({detail})")

    rng = random.Random(seed)
    sampled: list[dict[str, Any]] = []
    for category, quota in QUOTAS.items():
        pool = sorted(pools[category], key=lambda case: (case["source_file"], case["source_case_id"]))
        sampled.extend(rng.sample(pool, quota))

    validation = validate_benchmark(sampled)
    if not validation["valid"]:
        raise SamplingError(f"internal validation failed: {validation['checks']}")
    return {
        "schema_version": 1,
        "case_count": len(sampled),
        "quotas": dict(QUOTAS),
        "sampling_seed": seed,
        "selection_policy": selection_policy,
        "groups": dict(Counter(str(case.get("group") or "") for case in sampled)),
        "runner_requirements": {
            "purpose": "accuracy_only",
            "capacity_stress": False,
            "workers": [2, 4],
            "suite_timeout_seconds": None,
            "write_result_after_each_case": True,
            "print_completed_case_id": True,
        },
        "cases": sampled,
        "exclusion_log": exclusions,
        "validation": validation,
    }


def _parser() -> argparse.ArgumentParser:
    repository_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=repository_root / "docs" / "query_test")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--selection-policy",
        choices=("curated_v1", "rules"),
        default="curated_v1",
        help="Use the manuscript-reviewed set, or rule-only classification for test banks.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        benchmark = build_benchmark(args.input_dir, args.seed, args.selection_policy)
    except SamplingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(benchmark, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {benchmark['case_count']} cases to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
