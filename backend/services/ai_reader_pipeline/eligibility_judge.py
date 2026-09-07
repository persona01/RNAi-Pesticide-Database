"""Source-grounded eligibility decisions for AI Reader candidate records.

This module deliberately keeps experiment-role decisions separate from flat
database projection.  Candidate records remain database-shaped; the role and
quote below are internal audit metadata only.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


ELIGIBLE_ROLES = frozenset(
    {"intended_target", "independent_target", "eligible_optimization"}
)
INELIGIBLE_ROLES = frozenset(
    {
        "negative_control",
        "positive_control",
        "reference_control",
        "water_control",
        "vehicle_control",
        "untreated_control",
        "carrier_only_control",
        "comparator",
        "safety",
        "non_target",
    }
)
ALL_ROLES = ELIGIBLE_ROLES | INELIGIBLE_ROLES | {"uncertain"}

JUDGE_POLICY = """\
You are the independent AI Reader eligibility judge. Decide the experimental
role of every supplied candidate from the supplied source window only.

Allowed roles and decisions:
- intended_target, independent_target, eligible_optimization => eligible
- negative_control, positive_control, reference_control, water_control,
  vehicle_control, untreated_control, carrier_only_control, comparator,
  safety, non_target => ineligible
- uncertain => uncertain

Judge experimental purpose, not whether RNA was administered or whether an
effect was significant. An intended target with no significant effect remains
eligible. A target result compared with a water control is not itself a
control. Do not propagate a role by pest or gene name across experiments.

Return JSON only, with exactly:
{"decisions": [{"candidate_id": "...", "decision": "eligible|ineligible|uncertain",
"role": "...", "reason_code": "...", "source_quote": "..."}]}

Return exactly one decision for every candidate. Prefer a short verbatim
source_quote from the supplied source window when available; leave it empty
when exact quoting is uncertain. Do not add or change scientific database
fields.
"""


class EligibilityJudgeError(ValueError):
    """Raised when a judge response cannot be made contract-valid."""


@dataclass(frozen=True)
class EligibilityJudgeResult:
    decisions: list[dict[str, str]]
    accepted: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    uncertain: list[dict[str, Any]]
    repair_attempted: bool


def _normalized_quote_text(value: str) -> str:
    normalized = value.casefold().replace("\u00ad", "").replace("-", "")
    return " ".join(normalized.split())


def _quote_status(quote: str, window_text: str) -> str:
    if not quote:
        return "missing"
    if quote in window_text:
        return "exact_match"
    if _normalized_quote_text(quote) in _normalized_quote_text(window_text):
        return "normalized_match"
    return "unverified"


def _uncertain_decisions(
    candidate_ids: Sequence[str],
    *,
    reason_code: str,
) -> list[dict[str, str]]:
    return [
        {
            "candidate_id": candidate_id,
            "decision": "uncertain",
            "role": "uncertain",
            "reason_code": reason_code,
            "source_quote": "",
            "quote_status": "missing",
        }
        for candidate_id in candidate_ids
    ]


def _candidate_ids(candidates: Sequence[Mapping[str, Any]]) -> list[str]:
    ids: list[str] = []
    for index, candidate in enumerate(candidates):
        candidate_id = str(candidate.get("candidate_id") or "").strip()
        if not candidate_id:
            raise EligibilityJudgeError(
                f"Candidate at index {index} requires a non-empty candidate_id."
            )
        if candidate_id in ids:
            raise EligibilityJudgeError(f"Duplicate candidate_id: {candidate_id}")
        ids.append(candidate_id)
    return ids


def build_judge_messages(
    *,
    window_text: str,
    source_pages: Sequence[Any],
    candidates: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Build the source-grounded request without exposing unrelated windows."""
    payload = {
        "source_pages": list(source_pages),
        "source_window": window_text,
        "candidates": [dict(candidate) for candidate in candidates],
    }
    return [
        {"role": "system", "content": JUDGE_POLICY},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def _validate_response(
    response: Any,
    *,
    candidate_ids: Sequence[str],
    window_text: str,
) -> list[dict[str, str]]:
    if not isinstance(response, Mapping) or set(response) != {"decisions"}:
        raise EligibilityJudgeError(
            "Judge response must be an object containing only decisions."
        )
    raw_decisions = response.get("decisions")
    if not isinstance(raw_decisions, list):
        raise EligibilityJudgeError("Judge decisions must be an array.")

    expected = set(candidate_ids)
    seen: set[str] = set()
    decisions: list[dict[str, str]] = []
    required = {"candidate_id", "decision", "role", "reason_code", "source_quote"}
    for index, raw in enumerate(raw_decisions):
        if not isinstance(raw, Mapping) or set(raw) != required:
            raise EligibilityJudgeError(
                f"Decision at index {index} must contain exactly {sorted(required)}."
            )
        item = {key: str(raw.get(key) or "").strip() for key in required}
        candidate_id = item["candidate_id"]
        if candidate_id not in expected:
            raise EligibilityJudgeError(f"Unknown candidate_id: {candidate_id}")
        if candidate_id in seen:
            raise EligibilityJudgeError(f"Duplicate decision: {candidate_id}")
        seen.add(candidate_id)

        role = item["role"]
        decision = item["decision"]
        if role not in ALL_ROLES:
            raise EligibilityJudgeError(f"Unknown role for {candidate_id}: {role}")
        expected_decision = (
            "eligible"
            if role in ELIGIBLE_ROLES
            else "ineligible"
            if role in INELIGIBLE_ROLES
            else "uncertain"
        )
        if decision != expected_decision:
            raise EligibilityJudgeError(
                f"Role/decision mismatch for {candidate_id}: "
                f"{role} requires {expected_decision}."
            )
        if not item["reason_code"]:
            raise EligibilityJudgeError(
                f"Decision for {candidate_id} requires a reason_code."
            )
        quote = item["source_quote"]
        item["quote_status"] = _quote_status(quote, window_text)
        decisions.append(item)

    missing = [candidate_id for candidate_id in candidate_ids if candidate_id not in seen]
    if missing:
        raise EligibilityJudgeError(
            "Missing decisions for candidate_id(s): " + ", ".join(missing)
        )
    return decisions


def judge_candidates(
    *,
    window_text: str,
    source_pages: Sequence[Any],
    candidates: Sequence[Mapping[str, Any]],
    llm_call: Callable[[list[dict[str, str]]], Any],
) -> EligibilityJudgeResult:
    """Judge a window batch, allowing one policy-preserving schema repair."""
    prepared = [dict(candidate) for candidate in candidates]
    candidate_ids = _candidate_ids(prepared)
    messages = build_judge_messages(
        window_text=window_text,
        source_pages=source_pages,
        candidates=prepared,
    )
    response = llm_call(messages)
    repair_attempted = False
    try:
        decisions = _validate_response(
            response, candidate_ids=candidate_ids, window_text=window_text
        )
    except EligibilityJudgeError as initial_error:
        repair_attempted = True
        repair_messages = [
            {
                "role": "system",
                "content": (
                    JUDGE_POLICY
                    + "\nRepair the invalid prior response to this exact contract. "
                    "Apply the complete eligibility policy again; do not merely "
                    "preserve prior decisions."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "validation_error": str(initial_error),
                        "invalid_response": response,
                        "source_pages": list(source_pages),
                        "source_window": window_text,
                        "candidates": prepared,
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        repaired = llm_call(repair_messages)
        try:
            decisions = _validate_response(
                repaired, candidate_ids=candidate_ids, window_text=window_text
            )
        except EligibilityJudgeError as repair_error:
            decisions = _uncertain_decisions(
                candidate_ids,
                reason_code=f"judge_contract_invalid:{repair_error}",
            )

    grounded_decisions: list[dict[str, str]] = []
    for decision in decisions:
        if (
            decision["decision"] == "ineligible"
            and decision.get("quote_status") not in {"exact_match", "normalized_match"}
        ):
            grounded_decisions.append(
                {
                    **decision,
                    "decision": "uncertain",
                    "role": "uncertain",
                    "reason_code": (
                        "ungrounded_ineligible:"
                        + str(decision.get("reason_code") or "unspecified")
                    ),
                }
            )
        else:
            grounded_decisions.append(decision)
    decisions = grounded_decisions

    decision_by_id = {item["candidate_id"]: item for item in decisions}
    accepted = [
        item
        for item in prepared
        if decision_by_id[item["candidate_id"]]["decision"] == "eligible"
    ]
    rejected = [
        {**item, "eligibility": decision_by_id[item["candidate_id"]]}
        for item in prepared
        if decision_by_id[item["candidate_id"]]["decision"] == "ineligible"
    ]
    uncertain = [
        {**item, "eligibility": decision_by_id[item["candidate_id"]]}
        for item in prepared
        if decision_by_id[item["candidate_id"]]["decision"] == "uncertain"
    ]
    return EligibilityJudgeResult(
        decisions=decisions,
        accepted=accepted,
        rejected=rejected,
        uncertain=uncertain,
        repair_attempted=repair_attempted,
    )
