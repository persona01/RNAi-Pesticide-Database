from __future__ import annotations

import json

from pydantic import ValidationError

from .contracts import (
    JudgeOutput,
    RejectedEvidence,
    StageContractError,
    TaskJudgement,
)


class Judge:
    def __init__(self, llm_call):
        self.llm_call = llm_call

    def run(self, context: dict) -> tuple[JudgeOutput, dict]:
        schema = JudgeOutput.model_json_schema()
        raw = self.llm_call("judge", [
            {
                "role": "system",
                "content": (
                    "You are the AI Assistant Judge. Return JSON matching schema. Judge task coverage only. "
                    "Use compact JSON and concise missing-part descriptions. Do not restate covered facts. "
                    "Use exact evidence ids. Arrays only for collection fields. "
                    "For each task, accepted_evidence_ids may contain only ids listed for that task in allowed_answer_evidence_ids_by_task. "
                    "Never output tools, params, SQL, or answer text. "
                    "Rejected evidence is not answer evidence; use it only for missing parts or rejection reasons. "
                    "context.requirement_evaluations is the deterministic structural coverage result. "
                    "Assess semantic task, field, and scope alignment; do not invent additional mandatory answer fields. "
                    "Optional enrichments such as a table or row preview never make an otherwise complete answer insufficient. "
                    "Evidence marked partial remains usable for the covered requirement and must not be rejected merely because another requirement is unresolved. "
                    "Treat projected rows as representative when evidence says the projection is sampled or truncated; do not require every database row in the prompt. "
                    "Use total_count as the total matching record count. returned_count is the current database page size, and projected_count is the number of rows visible here. "
                    "For graph_evidence_query, counts measure evidence units matching the supplied anchors and fixed path in the published public graph; they are not database-wide record counts. "
                    "Graph validation_status, review_flags and source locators qualify the facts; no graph match establishes global absence. "
                    "Do not use row_count or total_returned as the total match count. page_out_of_range means the requested page is empty, not that the database has zero matching records. "
                    "Compare each task with evidence.semantic_provenance and source_params. Reject evidence when resolved_fields or effective_scope answer a different task, entity, field, or filter than requested. "
                    "Missing semantic_provenance is unverified, not automatically invalid; reject only when the available lineage or facts demonstrate a task, field, or scope mismatch. "
                    "If one task has accepted evidence and another has rejected evidence, keep accepted task enough and reject only failed parts.\n"
                    "Tool path warnings are advisory; do not reject solely because of a warning. "
                    "Accept evidence if facts cover the task; otherwise mark only the missing part.\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ])
        try:
            parsed = JudgeOutput.model_validate(raw)
            return self._enforce_answer_evidence_roles(parsed, context), raw
        except ValidationError as exc:
            raise StageContractError("judge", str(exc), raw) from exc

    @staticmethod
    def _enforce_answer_evidence_roles(
        output: JudgeOutput,
        context: dict,
    ) -> JudgeOutput:
        """Keep Judge semantic authority inside Executor's immutable roles."""

        declared = context.get("allowed_answer_evidence_ids_by_task") or {}
        allowed_by_task = {
            str(task_id): {
                str(evidence_id)
                for evidence_id in evidence_ids or ()
                if str(evidence_id)
            }
            for task_id, evidence_ids in declared.items()
        }
        tasks: list[TaskJudgement] = []
        for judgement in output.tasks:
            allowed = allowed_by_task.get(judgement.task_id, set())
            accepted = tuple(
                evidence_id
                for evidence_id in judgement.accepted_evidence_ids
                if evidence_id in allowed
            )
            forbidden = tuple(
                evidence_id
                for evidence_id in judgement.accepted_evidence_ids
                if evidence_id not in allowed
            )
            rejected = list(judgement.rejected_evidence)
            rejected_ids = {item.evidence_id for item in rejected}
            rejected.extend(
                RejectedEvidence(
                    evidence_id=evidence_id,
                    reason_code="wrong_question_part",
                )
                for evidence_id in forbidden
                if evidence_id not in rejected_ids
            )
            missing = list(judgement.missing_question_parts)
            if forbidden and not accepted and not missing:
                missing.append("answer evidence")
            tasks.append(TaskJudgement(
                task_id=judgement.task_id,
                enough=judgement.enough and not forbidden,
                accepted_evidence_ids=accepted,
                rejected_evidence=tuple(rejected),
                missing_question_parts=tuple(missing),
            ))
        return JudgeOutput(
            tasks=tuple(tasks),
            uncovered_question_parts=output.uncovered_question_parts,
        )
