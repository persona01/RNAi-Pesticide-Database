from tools.paper_evaluation.dual_assistant_metrics import aggregate


def test_uniform_usable_strict_and_fully_correct_rates_are_reported():
    payload = {
        "benchmark_suite": "natural_language",
        "reviewed_cases": [
            {"category": "single_field", "systems": {"v16": {"score": 0.5}, "no_tool": {"score": 0.0}}},
            {"category": "single_field", "systems": {"v16": {"score": 0.75}, "no_tool": {"score": 0.5}}},
        ],
    }
    result = aggregate(payload)
    metrics = result["systems"]["v16"]["by_category"]["single_field"]
    assert metrics["mean_score"] == 0.625
    assert metrics["usable_success_count"] == 2
    assert metrics["usable_success_rate"] == 1.0
    assert metrics["strict_success_count"] == 1
    assert metrics["strict_success_rate"] == 0.5
    assert metrics["fully_correct_count"] == 0
    assert metrics["fully_correct_rate"] == 0.0
    assert result["thresholds"] == {
        "usable": 0.5,
        "strict": 0.75,
        "fully_correct": 1.0,
    }
    assert "headline_success" not in result["systems"]["v16"]["overall"]
    assert "headline_thresholds" not in result["systems"]["v16"]


def test_diagnostic_suite_is_not_labeled_real_user_accuracy():
    payload = {
        "benchmark_suite": "diagnostic_challenge",
        "reviewed_cases": [
            {"category": "normalization", "systems": {"v16": {"score": 1.0}, "no_tool": {"score": 0.0}}}
        ],
    }
    result = aggregate(payload)
    assert result["report_label"] == "diagnostic challenge performance"
