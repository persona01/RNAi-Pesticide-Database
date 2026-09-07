from tools.paper_evaluation.build_dual_assistant_reviews import DIAGNOSTIC, NATURAL, build_suite


def test_reviews_cover_all_cases_and_reuse_only_exact_initial_questions():
    natural = build_suite("natural_language", NATURAL)
    diagnostic = build_suite("diagnostic_challenge", DIAGNOSTIC)
    for payload, expected_new, expected_reused in (
        (natural, 30, 20),
        (diagnostic, 39, 11),
    ):
        assert len(payload["reviewed_cases"]) == 50
        origins = [item["adjudication_origin"] for item in payload["reviewed_cases"]]
        assert origins.count("new_gpt_snapshot_review") == expected_new
        assert origins.count("reused_exact_initial_question") == expected_reused


def test_review_stores_only_unified_usable_and_strict_statuses():
    payload = build_suite("diagnostic_challenge", DIAGNOSTIC)
    case = next(item for item in payload["reviewed_cases"] if item["case_id"] == "V16-DG-N-007")
    assert case["systems"]["v16"]["score"] == 0.5
    assert case["systems"]["v16"]["usable_success"] is True
    assert case["systems"]["v16"]["strict_success"] is False
    assert "headline_success" not in case["systems"]["v16"]
