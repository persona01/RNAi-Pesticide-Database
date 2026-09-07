import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_reader_pipeline.eligibility_judge import (
    EligibilityJudgeError,
    judge_candidates,
)


def test_judge_publishes_only_source_grounded_eligible_candidates():
    window_text = (
        "Larvae received dsV-ATPase as the intended RNAi treatment. "
        "Water-only insects served as the negative control."
    )
    candidates = [
        {"candidate_id": "w01-r001", "record": {"Target Gene": "V-ATPase"}},
        {"candidate_id": "w01-r002", "record": {"Notes": "water control"}},
    ]

    def llm_call(messages):
        assert "intended_target" in messages[0]["content"]
        return {
            "decisions": [
                {
                    "candidate_id": "w01-r001",
                    "decision": "eligible",
                    "role": "intended_target",
                    "reason_code": "explicit_target_treatment",
                    "source_quote": "Larvae received dsV-ATPase as the intended RNAi treatment.",
                },
                {
                    "candidate_id": "w01-r002",
                    "decision": "ineligible",
                    "role": "water_control",
                    "reason_code": "explicit_water_control",
                    "source_quote": "Water-only insects served as the negative control.",
                },
            ]
        }

    result = judge_candidates(
        window_text=window_text,
        source_pages=[4],
        candidates=candidates,
        llm_call=llm_call,
    )

    assert [item["candidate_id"] for item in result.accepted] == ["w01-r001"]
    assert [item["candidate_id"] for item in result.rejected] == ["w01-r002"]
    assert result.uncertain == []
    assert result.repair_attempted is False


def test_uncertain_candidate_is_returned_for_review_path():
    candidate = {"candidate_id": "w02-r001", "record": {"Target Pest": "Species A"}}

    result = judge_candidates(
        window_text="The relationship of this assay to the target experiment was unclear.",
        source_pages=[8],
        candidates=[candidate],
        llm_call=lambda messages: {
            "decisions": [
                {
                    "candidate_id": "w02-r001",
                    "decision": "uncertain",
                    "role": "uncertain",
                    "reason_code": "insufficient_role_context",
                    "source_quote": (
                        "The relationship of this assay to the target experiment was unclear."
                    ),
                }
            ]
        },
    )

    assert result.accepted == []
    assert result.rejected == []
    assert [item["candidate_id"] for item in result.uncertain] == ["w02-r001"]


def test_unverified_quote_does_not_block_role_decision():
    result = judge_candidates(
        window_text="The target treatment reduced larval survival.",
        source_pages=[1],
        candidates=[{"candidate_id": "w01-r001", "record": {"Target Gene": "A"}}],
        llm_call=lambda messages: {
            "decisions": [
                {
                    "candidate_id": "w01-r001",
                    "decision": "eligible",
                    "role": "intended_target",
                    "reason_code": "explicit_target_treatment",
                    "source_quote": "This quotation was paraphrased.",
                }
            ]
        },
    )

    assert [item["candidate_id"] for item in result.accepted] == ["w01-r001"]
    assert result.decisions[0]["quote_status"] == "unverified"


@pytest.mark.parametrize("source_quote", ["", "A paraphrase not present in the source."])
def test_ineligible_decision_without_grounded_quote_is_softened_to_uncertain(source_quote):
    result = judge_candidates(
        window_text="The role of this dsRNA treatment was not explicit.",
        source_pages=[1],
        candidates=[{"candidate_id": "w01-r001", "record": {"Target Gene": "A"}}],
        llm_call=lambda messages: {
            "decisions": [
                {
                    "candidate_id": "w01-r001",
                    "decision": "ineligible",
                    "role": "comparator",
                    "reason_code": "claimed_comparator",
                    "source_quote": source_quote,
                }
            ]
        },
    )

    assert result.rejected == []
    assert [item["candidate_id"] for item in result.uncertain] == ["w01-r001"]
    assert result.decisions[0]["decision"] == "uncertain"
    assert result.decisions[0]["role"] == "uncertain"
    assert result.decisions[0]["reason_code"] == "ungrounded_ineligible:claimed_comparator"


def test_result_groups_preserve_candidate_order_when_model_reorders_decisions():
    candidates = [
        {"candidate_id": "w01-r001", "record": {"Target Gene": "A"}},
        {"candidate_id": "w01-r002", "record": {"Target Gene": "B"}},
    ]
    window_text = "Both A and B were independently tested target treatments."
    result = judge_candidates(
        window_text=window_text,
        source_pages=[3],
        candidates=candidates,
        llm_call=lambda messages: {
            "decisions": [
                {
                    "candidate_id": "w01-r002",
                    "decision": "eligible",
                    "role": "independent_target",
                    "reason_code": "independent_target",
                    "source_quote": window_text,
                },
                {
                    "candidate_id": "w01-r001",
                    "decision": "eligible",
                    "role": "independent_target",
                    "reason_code": "independent_target",
                    "source_quote": window_text,
                },
            ]
        },
    )

    assert [item["candidate_id"] for item in result.accepted] == [
        "w01-r001",
        "w01-r002",
    ]


def test_invalid_response_is_repaired_once_with_the_complete_policy():
    calls = []
    window_text = "The dsRNA treatment was tested against the intended target."

    def llm_call(messages):
        calls.append(messages)
        if len(calls) == 1:
            return {"decisions": []}
        assert "eligible_optimization" in messages[0]["content"]
        assert "no significant effect remains" in messages[0]["content"]
        assert window_text in messages[1]["content"]
        return {
            "decisions": [
                {
                    "candidate_id": "w01-r001",
                    "decision": "eligible",
                    "role": "intended_target",
                    "reason_code": "explicit_target_treatment",
                    "source_quote": window_text,
                }
            ]
        }

    result = judge_candidates(
        window_text=window_text,
        source_pages=[2],
        candidates=[{"candidate_id": "w01-r001", "record": {"Target Gene": "A"}}],
        llm_call=llm_call,
    )

    assert len(calls) == 2
    assert result.repair_attempted is True
    assert [item["candidate_id"] for item in result.accepted] == ["w01-r001"]


@pytest.mark.parametrize(
    "invalid_response",
    [
        {"decisions": []},
        (
            {
                "decisions": [
                    {
                        "candidate_id": "unknown",
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "claimed_target",
                        "source_quote": "target treatment",
                    }
                ]
            }
        ),
        (
            {
                "decisions": [
                    {
                        "candidate_id": "w01-r001",
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "claimed_target",
                        "source_quote": "target treatment",
                    },
                    {
                        "candidate_id": "w01-r001",
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "claimed_target",
                        "source_quote": "target treatment",
                    },
                ]
            }
        ),
        (
            {
                "decisions": [
                    {
                        "candidate_id": "w01-r001",
                        "decision": "eligible",
                        "role": "water_control",
                        "reason_code": "water_control",
                        "source_quote": "target treatment",
                    }
                ]
            }
        ),
    ],
)
def test_invalid_contract_falls_back_to_uncertain_not_eligible(invalid_response):
    calls = 0

    def llm_call(messages):
        nonlocal calls
        calls += 1
        return invalid_response

    result = judge_candidates(
        window_text="This was the target treatment.",
        source_pages=[3],
        candidates=[
            {"candidate_id": "w01-r001", "record": {"Target Gene": "A"}}
        ],
        llm_call=llm_call,
    )

    assert calls == 2
    assert result.accepted == []
    assert result.rejected == []
    assert [item["candidate_id"] for item in result.uncertain] == ["w01-r001"]


def test_irreparable_contract_falls_back_to_uncertain_candidates():
    calls = 0

    def llm_call(messages):
        nonlocal calls
        calls += 1
        return {"invalid": []}

    result = judge_candidates(
        window_text="This was the target treatment.",
        source_pages=[3],
        candidates=[
            {"candidate_id": "w01-r001", "record": {"Target Gene": "A"}},
            {"candidate_id": "w01-r002", "record": {"Target Gene": "B"}},
        ],
        llm_call=llm_call,
    )

    assert calls == 2
    assert result.accepted == []
    assert result.rejected == []
    assert [item["candidate_id"] for item in result.uncertain] == [
        "w01-r001",
        "w01-r002",
    ]
    assert result.decisions[0]["reason_code"].startswith("judge_contract_invalid")
