from __future__ import annotations

from .contracts import JudgeReason


_JUDGE_REASON_MAP: dict[str, JudgeReason] = {
    "non_canonical_intent_shape": "scope_mismatch",
    "compiler_invalid_intent_shape": "scope_mismatch",
    "compiler_invalid_scope": "scope_mismatch",
    "invalid_operator": "scope_mismatch",
    "tool_slot_mismatch": "field_mismatch",
    "invalid_field_role": "field_mismatch",
    "invalid_tool_shape": "field_mismatch",
    "invalid_table_group": "field_mismatch",
    "invalid_value_evidence_path": "needs_value_normalization",
    "missing_value_origin": "needs_value_normalization",
    "tool_path_mismatch": "insufficient_coverage",
    "dependency_not_ready": "insufficient_coverage",
    "too_many_intents": "insufficient_coverage",
    "premature_clarification": "insufficient_coverage",
    "tool_execution_failure": "insufficient_coverage",
}


def to_judge_reason(internal: str | None) -> JudgeReason:
    reason = str(internal or "").strip()
    if not reason:
        return "insufficient_coverage"
    return _JUDGE_REASON_MAP.get(reason, "insufficient_coverage")

