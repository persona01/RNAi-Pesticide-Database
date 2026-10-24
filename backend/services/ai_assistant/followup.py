from __future__ import annotations

import json
import re
from typing import Callable

from .contracts import (
    EvidenceItem,
    FollowupOutput,
    FollowupProposal,
    role_supports_answer,
)


SUBJECTIVE_UNBOUND = re.compile(
    r"\b(best|optimal|important|promising|recommend|rank)\b",
    re.I,
)
OBJECTIVE_ANCHOR = re.compile(
    r"\b(highest|lowest|count|records?|list|show|find|search|distribution|compare|lc50|mortality|knockdown|effect|efficiency)\b",
    re.I,
)


class FollowupAnswerabilityVerifier:
    def verified_questions(
        self,
        proposals: tuple[FollowupProposal, ...],
        *,
        accepted_evidence: list[EvidenceItem],
    ) -> tuple[str, ...]:
        accepted_ids = {
            item.id
            for item in accepted_evidence
            if role_supports_answer(item.evidence_role)
            and item.kind in {"content_evidence", "empty_evidence"}
        }
        result: list[str] = []
        for proposal in proposals:
            question = proposal.question.strip()
            if not question or len(question) > 240:
                continue
            if SUBJECTIVE_UNBOUND.search(question) and not OBJECTIVE_ANCHOR.search(question):
                continue
            if not proposal.source_evidence_ids or any(
                evidence_id not in accepted_ids
                for evidence_id in proposal.source_evidence_ids
            ):
                continue
            if question not in result:
                result.append(question)
            if len(result) >= 2:
                break
        return tuple(result)

class FollowupStage:
    def __init__(self, llm_call: Callable):
        self.llm_call = llm_call
        self.verifier = FollowupAnswerabilityVerifier()

    def propose(
        self,
        *,
        question: str,
        answer: str,
        accepted_evidence: list[EvidenceItem],
    ) -> tuple[str, ...]:
        if not accepted_evidence:
            return ()
        context = {
            "question": question,
            "answer": answer[:1200],
            "accepted_evidence": [
                {
                    "id": item.id,
                    "task_id": item.task_id,
                    "tool": item.tool,
                    "summary": item.summary[:240],
                    "source_params": item.source_params,
                }
                for item in accepted_evidence[:8]
            ],
            "requirements": (
                "Return at most 2 followups. Each must cite existing "
                "source_evidence_ids."
            ),
        }
        try:
            raw = self.llm_call(
                "followup",
                [
                    {
                        "role": "system",
                        "content": (
                            "You propose next user questions for the AI Assistant. Return JSON: "
                            '{"followups":[{"question":"","rationale":"",'
                            '"source_evidence_ids":[]}]}'
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(context, ensure_ascii=False),
                    },
                ],
            )
            output = FollowupOutput.model_validate(raw)
        except Exception:
            return ()
        return self.verifier.verified_questions(
            output.followups,
            accepted_evidence=accepted_evidence,
        )
