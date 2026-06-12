from __future__ import annotations

import json
import re

from pydantic import ValidationError

from .contracts import ComposerOutput, EvidenceItem, StageContractError


class Composer:
    def __init__(self, llm_call):
        self.llm_call = llm_call

    def run(self, context: dict) -> tuple[ComposerOutput, dict]:
        schema = _compact_schema(ComposerOutput.model_json_schema())
        raw = self.llm_call("composer", [
            {
                "role": "system",
                "content": (
                    "You are v16 Composer. Use accepted evidence only. Return JSON matching schema. "
                    "Every major claim cites accepted evidence. Do not output used_evidence_ids; system derives it. "
                    "Numeric claims cite evidence containing numbers. Empty evidence only supports current DB absence. "
                    "Sort effects only within same metric+unit; qualitative sorting requires low confidence.\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ])
        try:
            raw = dict(raw)
            raw.pop("used_evidence_ids", None)
            if not raw.get("needs_clarification"):
                raw["clarification_question"] = str(raw.get("clarification_question") or "")
            elif not str(raw.get("clarification_question") or "").strip():
                raise StageContractError(
                    "composer",
                    "clarification_question is required when needs_clarification is true",
                    raw,
                )
            return ComposerOutput.model_validate(raw), raw
        except ValidationError as exc:
            raise StageContractError("composer", str(exc), raw) from exc

    def repair(self, context: dict, violations: tuple[str, ...]) -> tuple[ComposerOutput, dict]:
        repair_context = {
            "accepted_evidence": context.get("accepted_evidence") or [],
            "limitations": context.get("limitations") or [],
            "previous_answer": context.get("previous_answer") or {},
            "violations": list(violations),
        }
        return self.run(repair_context)

    @staticmethod
    def normalize_citations(answer: ComposerOutput, accepted: list[EvidenceItem]) -> ComposerOutput:
        if not accepted:
            return answer
        id_map: dict[str, str] = {}
        for item in accepted:
            id_map[item.id] = item.id
            match = re.search(r":e(\d+)$", item.id)
            if match:
                id_map[f"E{match.group(1)}"] = item.id
                id_map[f"e{match.group(1)}"] = item.id
                id_map[match.group(1)] = item.id
        updated_claims = [
            claim.model_copy(update={
                "evidence_ids": tuple(id_map.get(str(eid), str(eid)) for eid in claim.evidence_ids)
            })
            for claim in answer.claims
        ]
        return answer.model_copy(update={"claims": tuple(updated_claims)})


def _compact_schema(value):
    if isinstance(value, dict):
        return {
            key: _compact_schema(item)
            for key, item in value.items()
            if key not in {"title", "description", "default", "examples"}
        }
    if isinstance(value, list):
        return [_compact_schema(item) for item in value]
    return value
