from __future__ import annotations

import importlib.util
from copy import deepcopy
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT = REPO_ROOT / "docs" / "paper_evaluation" / "ai_reader_deepseek_v4"
V4_ROOT = ROOT / "benchmark_v4"
SCRIPT_PATH = (
    REPO_ROOT
    / "tools"
    / "paper_evaluation"
    / "evaluate_ai_reader_benchmark_v4.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("benchmark_v4", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_inputs(module):
    gold_path = V4_ROOT / "gold" / "paper_01.json"
    judgment = module.read_json(V4_ROOT / "judgments" / "paper_01.json")
    run_path = REPO_ROOT / judgment["prediction_path"]
    return (
        module.read_json(gold_path),
        judgment,
        module.read_json(run_path),
        gold_path,
        run_path,
    )


def test_v4_recomputes_a_complete_semantic_partition():
    module = load_module()
    gold, judgment, run, gold_path, run_path = load_inputs(module)

    result = module.validate_and_summarize(
        gold,
        judgment,
        run,
        gold_path=gold_path,
        run_path=run_path,
    )

    assert result["scored_gold_fact_count"] == 31
    assert result["content_counts"] == {
        "tp": 29,
        "fp_unsupported": 0,
        "fn": 2,
        "ambiguous": 0,
        "not_judged": 0,
        "standard_excluded": 0,
    }
    assert result["content_scores"] == {
        "precision": pytest.approx(1.0),
        "recall": pytest.approx(29 / 31),
        "f1": pytest.approx(58 / 60),
    }
    assert result["remaining_missing_gold_fact_ids"] == [
        "p01_g018",
        "p01_g023",
    ]
    assert result["model_rerun"] is False
    assert result["independent_gpt_judgment"] is False


def test_v4_reports_independent_judge_status_when_present():
    module = load_module()
    gold, judgment, run, gold_path, run_path = load_inputs(module)
    independent = deepcopy(judgment)
    independent["independent_gpt_judgment"] = True
    independent["judge_model"] = "gpt-5.4"

    result = module.validate_and_summarize(
        gold,
        independent,
        run,
        gold_path=gold_path,
        run_path=run_path,
    )

    assert result["formal_status"] == (
        "deterministic_v4_with_independent_gpt_judgment"
    )
    assert result["judge_model"] == "gpt-5.4"
    assert result["limits"][1] == "Independent judgment performed by gpt-5.4."


def test_v4_validates_every_explicit_public_reference():
    module = load_module()
    gold, judgment, run, gold_path, run_path = load_inputs(module)
    stale = deepcopy(judgment)
    stale["non_penalizing_predictions"][0]["public_value"] = "stale value"

    with pytest.raises(ValueError, match="public value mismatch"):
        module.validate_and_summarize(
            gold,
            stale,
            run,
            gold_path=gold_path,
            run_path=run_path,
        )


def test_v4_gold_and_judgment_hashes_are_locked():
    module = load_module()
    gold, judgment, run, gold_path, run_path = load_inputs(module)

    assert module.file_sha256(gold_path) == judgment["gold_file_sha256"]
    assert module.file_sha256(run_path) == judgment["prediction_file_sha256"]


def test_v4_standard_matches_the_production_contract():
    standard = (ROOT / "BENCHMARK_STANDARD_V4.md").read_text(encoding="utf-8")
    normalized_standard = " ".join(standard.split())
    prompt = (
        REPO_ROOT / "backend" / "services" / "ai_article_search_prompt.py"
    ).read_text(encoding="utf-8")

    assert "Gene Type" in standard
    assert "production contract intentionally suppresses" in normalized_standard
    assert "Bare or naked dsRNA is not a carrier" in normalized_standard
    assert "must not be counted" in normalized_standard
    assert "Gene Type are temporarily excluded" in prompt
    assert "bare dsRNA is not a carrier" in prompt


def test_v4_scores_tracer_dose_and_biologically_staged_timing():
    module = load_module()
    policy = module.read_json(V4_ROOT / "policy.json")
    core_ids = set(policy["paper_01_core_gold_fact_ids"])
    excluded_ids = set(policy["excluded_source_gold_fact_ids"])
    standard = (ROOT / "BENCHMARK_STANDARD_V4.md").read_text(encoding="utf-8")

    assert {"p01_g018", "p01_g023"} <= core_ids
    assert not {"p01_g018", "p01_g023"} & excluded_ids
    assert "Study-reported RNA doses are scored" in standard
    assert "Multi-stage timing must be preserved" in standard


def test_v4_chain_diagnosis_classifies_all_requested_issues():
    diagnosis = (V4_ROOT / "CHAIN_DIAGNOSIS_PAPER_01.md").read_text(
        encoding="utf-8"
    )

    for issue_id in ("1.4", "1.5", "1.8", "2.1", "2.5", "2.6", "2.8"):
        assert issue_id in diagnosis
    assert "Two of the seven items remain V4 headline accuracy errors" in diagnosis


def test_v4_paper08_standard_exclusions_are_not_counted_as_fn():
    module = load_module()
    test_root = (
        V4_ROOT
        / "random_tests"
        / "20260728_paper_08"
    )
    gold_path = test_root / "gold" / "paper_08.json"
    judgment = module.read_json(test_root / "judgment" / "paper_08.json")
    run_path = REPO_ROOT / judgment["prediction_path"]

    result = module.validate_and_summarize(
        module.read_json(gold_path),
        judgment,
        module.read_json(run_path),
        gold_path=gold_path,
        run_path=run_path,
    )

    assert set(judgment["standard_excluded_gold_fact_ids"]) == {
        "p08_g021",
        "p08_g022",
        "p08_g045",
        "p08_g046",
    }
    assert result["scored_gold_fact_count"] == 50
    assert result["content_counts"] == {
        "tp": 48,
        "fp_unsupported": 19,
        "fn": 2,
        "ambiguous": 0,
        "not_judged": 0,
        "standard_excluded": 4,
    }
    assert result["content_scores"] == {
        "precision": pytest.approx(48 / 67),
        "recall": pytest.approx(48 / 50),
        "f1": pytest.approx(96 / 117),
    }
    assert result["benchmark_version"] == "ai-reader-benchmark-v4-r1"
    assert result["standard_revision_manifest_path"].endswith(
        "benchmark_v4/revisions/20260728-r1.json"
    )


def test_v4_standard_excludes_construct_sizes_exhaustive_matrices_and_secondary_null_endpoints():
    standard = (ROOT / "BENCHMARK_STANDARD_V4.md").read_text(encoding="utf-8")
    normalized = " ".join(standard.split())

    assert "Cloning insert size and fused-construct architecture are optional" in normalized
    assert "Exhaustive treatment-by-time matrix coverage is optional" in normalized
    assert "Secondary unchanged phenotypic endpoints are optional" in normalized


def test_v4_r2_standard_uses_broad_delivery_material_and_excludes_specific_instar():
    standard = (ROOT / "BENCHMARK_STANDARD_V4_R2.md").read_text(
        encoding="utf-8"
    )
    normalized = " ".join(standard.split())

    assert "ai-reader-benchmark-v4-r2" in standard
    assert "specific instar, age, or molting-stage detail" in normalized
    assert "`Delivery Material` is a broad semantic field" in normalized
    assert "`water`, `distilled water`, `deionized water`" in normalized
    assert "water used to deliver an eligible RNA treatment" in normalized
    assert "must not require a more specific carrier" in normalized


def test_v4_revision_manifest_locks_the_paper08_scope_overlay():
    module = load_module()
    test_root = V4_ROOT / "random_tests" / "20260728_paper_08"
    gold_path = test_root / "gold" / "paper_08.json"
    judgment = module.read_json(test_root / "judgment" / "paper_08.json")
    run_path = REPO_ROOT / judgment["prediction_path"]
    stale = deepcopy(judgment)
    stale["standard_excluded_gold_fact_ids"].remove("p08_g046")
    stale["missing_gold_fact_ids"].append("p08_g046")

    with pytest.raises(
        ValueError, match="standard-excluded facts differ from revision manifest"
    ):
        module.validate_and_summarize(
            module.read_json(gold_path),
            stale,
            module.read_json(run_path),
            gold_path=gold_path,
            run_path=run_path,
        )


def test_v4_accepts_a_multi_paper_prediction_freeze():
    module = load_module()
    suite_root = ROOT / "full10_real_llm_v4r2_20260728"
    gold_path = suite_root / "gold" / "paper_09.json"
    judgment = module.read_json(suite_root / "judgments" / "paper_09.json")
    run_path = REPO_ROOT / judgment["prediction_path"]

    result = module.validate_and_summarize(
        module.read_json(gold_path),
        judgment,
        module.read_json(run_path),
        gold_path=gold_path,
        run_path=run_path,
    )

    assert result["paper_index"] == 9
    assert result["content_counts"]["tp"] == 18
    assert result["content_counts"]["fp_unsupported"] == 1
    assert result["content_counts"]["fn"] == 2


def test_v4_paper03_unified_r2_keeps_broad_stage_and_requested_fps():
    module = load_module()
    paper_root = ROOT / "gpt54_independent_v4_verification_20260728_paper03"
    gold_path = paper_root / "gold" / "paper_03.json"
    judgment = module.read_json(
        paper_root / "judgments" / "paper_03_r2_unified.json"
    )
    run_path = REPO_ROOT / judgment["prediction_path"]

    result = module.validate_and_summarize(
        module.read_json(gold_path),
        judgment,
        module.read_json(run_path),
        gold_path=gold_path,
        run_path=run_path,
    )

    assert "p03_g002" in judgment["matched_gold_fact_ids"]
    assert judgment["standard_excluded_gold_fact_ids"] == []
    assert result["content_counts"]["tp"] == 13
    assert result["content_counts"]["fp_unsupported"] == 3
    assert result["content_counts"]["fn"] == 1
    unsupported_projection_ids = {
        item["projection_id"]
        for item in result["remaining_unsupported_prediction_facts"]
    }
    assert unsupported_projection_ids == {
        "projection_f0c5ea4f88ecd2b6a37d",
        "projection_6f53ee0e06f024752a9e",
        "projection_9a3ebb105326dcf5412c",
    }


def test_v4_policy_contains_only_generic_scope_rules():
    policy = (V4_ROOT / "policy.json").read_text(encoding="utf-8")

    assert '"benchmark_version": "ai-reader-benchmark-v4-r1"' in policy
    assert "p08_g021" not in policy
    assert "paper_08_standard_excluded_gold_fact_ids" not in policy
