import sys
from pathlib import Path


TEST_SCRIPTS = Path(__file__).resolve().parents[2] / "tools" / "evaluation" / "assistant"
sys.path.insert(0, str(TEST_SCRIPTS))

import run_ai_assistant_evidence as runner  # noqa: E402


def test_archived_assertion_is_not_scored_as_a_failed_contract_check():
    checks = {}
    runner._apply_behavior_checks(
        checks,
        ["canonical_literal_can_skip_value_search"],
        {"metadata": {"pipeline": "evidence_assistant"}},
        ["top_values"],
        [],
    )

    assert checks == {}
    assert runner._case_excluded_from_sse_contract({
        "group": "B value_normalization",
        "expected": {
            "assertions": ["canonical_literal_can_skip_value_search"],
        },
    })


def test_active_tool_contract_assertion_is_still_scored():
    checks = {}
    runner._apply_behavior_checks(
        checks,
        ["rank_tool_used"],
        {"metadata": {"pipeline": "evidence_assistant"}},
        ["top_values"],
        [],
    )

    assert checks == {"rank_tool_used": True}
