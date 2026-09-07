import json
from pathlib import Path

import pytest

from tools.paper_evaluation.aggregate_ai_reader_benchmark_v4 import (
    aggregate,
    render_report,
    scores,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SUITE_ROOT = (
    REPO_ROOT
    / "docs"
    / "paper_evaluation"
    / "ai_reader_deepseek_v4"
    / "full10_real_llm_v4r2_20260728"
)


def _evaluation(
    paper_index: int,
    *,
    tp: int,
    fp: int,
    fn: int,
) -> dict:
    return {
        "schema_version": "ai-reader-benchmark-evaluation-v4",
        "paper_index": paper_index,
        "content_counts": {
            "tp": tp,
            "fp_unsupported": fp,
            "fn": fn,
            "standard_excluded": 0,
            "ambiguous": 0,
            "not_judged": 0,
        },
        "content_scores": scores(tp, fp, fn),
        "source_gold_fact_count": tp + fn,
        "scored_gold_fact_count": tp + fn,
        "projection_eligibility": {
            "unique_ineligible_contexts": 0,
            "affected_projection_rows": 0,
        },
        "strict_owner_misbinding_count": 0,
        "benchmark_version": "ai-reader-benchmark-v4-r2",
        "independent_gpt_judgment": True,
        "judge_model": "gpt-5.4",
    }


def test_aggregate_uses_micro_counts_and_reports_macro_f1() -> None:
    result = aggregate(
        [
            (Path("paper_01.json"), _evaluation(1, tp=8, fp=2, fn=2)),
            (Path("paper_02.json"), _evaluation(2, tp=1, fp=0, fn=0)),
        ],
        benchmark_version="ai-reader-benchmark-v4-r2",
    )

    assert result["counts"] == {"tp": 9, "fp": 2, "fn": 2}
    assert result["micro_scores"]["f1"] == pytest.approx(18 / 22)
    assert result["macro_scores"]["f1"] == pytest.approx(0.9)
    assert "| 1 | 8 | 2 | 2 |" in render_report(result)


def test_aggregate_rejects_duplicate_paper_indices() -> None:
    with pytest.raises(ValueError, match="duplicate paper index"):
        aggregate(
            [
                (Path("one.json"), _evaluation(1, tp=1, fp=0, fn=0)),
                (Path("two.json"), _evaluation(1, tp=1, fp=0, fn=0)),
            ],
            benchmark_version="ai-reader-benchmark-v4-r2",
        )


def test_aggregate_rejects_stale_per_paper_scores() -> None:
    stale = _evaluation(1, tp=1, fp=0, fn=0)
    stale["content_scores"]["f1"] = 0

    with pytest.raises(ValueError, match="inconsistent f1"):
        aggregate(
            [(Path("paper_01.json"), stale)],
            benchmark_version="ai-reader-benchmark-v4-r2",
        )


def test_aggregate_rejects_the_wrong_paper_set() -> None:
    with pytest.raises(ValueError, match="paper index set mismatch"):
        aggregate(
            [(Path("paper_01.json"), _evaluation(1, tp=1, fp=0, fn=0))],
            benchmark_version="ai-reader-benchmark-v4-r2",
            expected_paper_indices={1, 2},
        )


def test_aggregate_computes_the_frozen_rerun_subset() -> None:
    freeze = {
        "benchmark_version": "ai-reader-benchmark-v4-r2",
        "papers": [
            {
                "paper_index": 2,
                "projection_count": 3,
                "elapsed_seconds": 10,
            }
        ],
        "eligibility_mode": "frozen",
        "model_id": "deepseek-v4-flash",
    }
    result = aggregate(
        [
            (Path("paper_01.json"), _evaluation(1, tp=8, fp=2, fn=2)),
            (Path("paper_02.json"), _evaluation(2, tp=9, fp=1, fn=1)),
        ],
        benchmark_version="ai-reader-benchmark-v4-r2",
        prediction_freeze=freeze,
    )

    assert result["new_real_llm_rerun"]["counts"] == {
        "tp": 9,
        "fp": 1,
        "fn": 1,
    }
    assert result["new_real_llm_rerun"]["micro_scores"]["f1"] == pytest.approx(
        0.9
    )


def test_aggregate_rejects_freeze_version_mismatch() -> None:
    freeze = {
        "benchmark_version": "ai-reader-benchmark-v4-r999",
        "papers": [],
        "eligibility_mode": "frozen",
        "model_id": "deepseek-v4-flash",
    }
    with pytest.raises(
        ValueError, match="prediction freeze benchmark version mismatch"
    ):
        aggregate(
            [(Path("paper_01.json"), _evaluation(1, tp=1, fp=0, fn=0))],
            benchmark_version="ai-reader-benchmark-v4-r2",
            prediction_freeze=freeze,
        )


def test_aggregate_rejects_incomplete_judgments() -> None:
    incomplete = _evaluation(1, tp=1, fp=0, fn=0)
    incomplete["content_counts"]["ambiguous"] = 1
    incomplete["source_gold_fact_count"] = 2
    incomplete["scored_gold_fact_count"] = 2

    with pytest.raises(ValueError, match="incomplete judgment"):
        aggregate(
            [(Path("paper_01.json"), incomplete)],
            benchmark_version="ai-reader-benchmark-v4-r2",
            require_complete=True,
        )


def test_aggregate_summarizes_gold_eligibility_and_owner_counts() -> None:
    evaluation = _evaluation(1, tp=1, fp=0, fn=0)
    evaluation["source_gold_fact_count"] = 2
    evaluation["content_counts"]["standard_excluded"] = 1
    evaluation["projection_eligibility"] = {
        "unique_ineligible_contexts": 2,
        "affected_projection_rows": 3,
    }
    evaluation["strict_owner_misbinding_count"] = 4

    result = aggregate(
        [(Path("paper_01.json"), evaluation)],
        benchmark_version="ai-reader-benchmark-v4-r2",
    )

    assert result["source_gold_fact_count"] == 2
    assert result["scored_gold_fact_count"] == 1
    assert result["standard_excluded"] == 1
    assert result["projection_eligibility"] == {
        "unique_ineligible_contexts": 2,
        "affected_projection_rows": 3,
    }
    assert result["strict_owner_misbinding_count"] == 4


def test_full10_suite_and_report_are_reproducible() -> None:
    relative_paths = [
        Path(
            "docs/paper_evaluation/ai_reader_deepseek_v4/"
            "full10_real_llm_v4r2_20260728/existing_r2/"
            "EVALUATION_PAPER_01.json"
        ),
        Path(
            "docs/paper_evaluation/ai_reader_deepseek_v4/"
            "full10_real_llm_v4r2_20260728/evaluations/paper_02.json"
        ),
        Path(
            "docs/paper_evaluation/ai_reader_deepseek_v4/"
            "gpt54_independent_v4_verification_20260728_paper03/"
            "EVALUATION_R2_UNIFIED.json"
        ),
        *[
            Path(
                "docs/paper_evaluation/ai_reader_deepseek_v4/"
                f"full10_real_llm_v4r2_20260728/evaluations/paper_{n:02d}.json"
            )
            for n in (4, 5, 6)
        ],
        Path(
            "docs/paper_evaluation/ai_reader_deepseek_v4/"
            "full10_real_llm_v4r2_20260728/existing_r2/"
            "EVALUATION_PAPER_07.json"
        ),
        *[
            Path(
                "docs/paper_evaluation/ai_reader_deepseek_v4/"
                f"full10_real_llm_v4r2_20260728/evaluations/paper_{n:02d}.json"
            )
            for n in (8, 9, 10)
        ],
    ]
    evaluations = [
        (
            path,
            json.loads((REPO_ROOT / path).read_text(encoding="utf-8")),
        )
        for path in relative_paths
    ]
    freeze = json.loads(
        (SUITE_ROOT / "PREDICTION_FREEZE.json").read_text(encoding="utf-8")
    )

    result = aggregate(
        evaluations,
        benchmark_version="ai-reader-benchmark-v4-r2",
        prediction_freeze=freeze,
        expected_paper_indices=set(range(1, 11)),
        require_complete=True,
    )

    stored = json.loads(
        (SUITE_ROOT / "SUITE_EVALUATION.json").read_text(encoding="utf-8")
    )
    assert result == stored
    assert render_report(result) == (SUITE_ROOT / "REPORT.md").read_text(
        encoding="utf-8"
    )
