from collections import Counter

from tools.paper_evaluation.build_dual_assistant_benchmarks import QUOTAS, build


def test_dual_benchmarks_are_english_disjoint_and_quota_complete():
    natural, diagnostic, manifest = build()
    assert natural["validation"]["valid"]
    assert diagnostic["validation"]["valid"]
    assert all(case["question"].isascii() for case in natural["cases"] + diagnostic["cases"])
    assert Counter(case["benchmark_category"] for case in natural["cases"]) == Counter(QUOTAS)
    assert Counter(case["benchmark_category"] for case in diagnostic["cases"]) == Counter(QUOTAS)
    assert {case["id"] for case in natural["cases"]}.isdisjoint(
        {case["id"] for case in diagnostic["cases"]}
    )
    assert manifest["incremental_case_count"] + manifest["reused_initial_count"] == 100
    assert all(
        "correction" not in case["expected"]["terminal"]
        for case in natural["cases"] + diagnostic["cases"]
    )


def test_rewritten_cases_are_never_marked_as_initial_reuse():
    natural, diagnostic, _ = build()
    for case in natural["cases"] + diagnostic["cases"]:
        if case["id"].startswith(("V16-NL-", "V16-DG-")):
            assert case["result_origin"] in {"new_run", "rewritten_run"}
