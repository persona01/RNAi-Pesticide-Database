from __future__ import annotations

from typing import get_args

from .contracts import JudgeReason


_JUDGE_REASON_MAP: dict[str, JudgeReason] = {
    "compiler_invalid_intent_shape": "scope_mismatch",
    "compiler_invalid_scope": "scope_mismatch",
    "compiler_conflicting_scope_values": "scope_mismatch",
    "compiler_scope_requirement_conflict": "scope_mismatch",
    "compiler_scope_not_in_requirement": "scope_mismatch",
    "compiler_missing_comparison_scope_contract": "scope_mismatch",
    "compiler_source_set_conflict": "scope_mismatch",
    "compiler_source_not_in_requirement": "scope_mismatch",
    "compiler_ambiguous_source_set": "scope_mismatch",
    "compiler_semantic_field_conflict": "field_mismatch",
    "compiler_missing_task_field_contract": "field_mismatch",
    "compiler_invalid_field": "field_mismatch",
    "compiler_invalid_table_group": "scope_mismatch",
    "compiler_semantic_domain_ambiguous": "field_mismatch",
    "compiler_semantic_domain_unresolved": "field_mismatch",
    "compiler_operation_requirement_mismatch": "wrong_question_part",
    "compiler_unknown_dependency": "needs_value_normalization",
    "invalid_value_evidence_path": "needs_value_normalization",
    "dependency_not_ready": "insufficient_coverage",
    "dependency_empty_result": "empty_not_sufficient",
    "dependency_failed_source": "insufficient_coverage",
    "dependency_rejected_source": "insufficient_coverage",
    "tool_execution_failure": "insufficient_coverage",
}


def to_judge_reason(internal: str | None) -> JudgeReason:
    reason = str(internal or "").strip()
    if not reason:
        return "insufficient_coverage"
    if reason in get_args(JudgeReason):
        return reason
    return _JUDGE_REASON_MAP.get(reason, "insufficient_coverage")
