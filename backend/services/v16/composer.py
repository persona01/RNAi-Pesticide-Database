from __future__ import annotations

import json

from pydantic import ValidationError

from .contracts import ComposerOutput, StageContractError


class Composer:
    def __init__(self, llm_call):
        self.llm_call = llm_call

    def run(self, context: dict) -> tuple[ComposerOutput, dict]:
        schema = _compact_schema(ComposerOutput.model_json_schema())
        answer_packet = _answer_packet(context)
        payload = {"answer_packet": answer_packet}
        raw = self.llm_call("composer", [
            {
                "role": "system",
                "content": (
                    "You are v16 Composer. Consume only answer_packet and use its supported evidence. "
                    "Return JSON matching schema. "
                    "Evidence marked accepted supports confirmed answer facts. "
                    "Report confirmed partial results and state unresolved requirements as limitations. "
                    "Keep every claim within its owning task. "
                    "If explanation_frame.requested is true, treat explanation_frame as a control frame only. "
                    "Use it to order and scope the answer, but get facts only from answer_packet evidence. "
                    "Do not restate the same mark twice or turn frame metadata into a second explanation. "
                    "Do not refuse solely because accepted evidence is partial, tabular, or lacks extra fields. "
                    "Every major claim cites accepted evidence. Do not output used_evidence_ids; system derives it. "
                    "For paginated rows, total_count is the complete match count. returned_count, row_count, "
                    "and total_returned describe only the current page and must never be stated as the database total. "
                    "Empty evidence only supports current DB absence. "
                    "Avoid ranking effects across different metric+unit groups; use low confidence if summarizing qualitative comparisons.\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=False),
            },
        ])
        try:
            raw = dict(raw)
            raw.pop("used_evidence_ids", None)
            for key in ("claims", "limitations"):
                if raw.get(key) is None:
                    raw[key] = []
            return ComposerOutput.model_validate(raw), raw
        except ValidationError as exc:
            raise StageContractError("composer", str(exc), raw) from exc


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


def _answer_packet(context: dict) -> dict:
    """Return Composer's sole factual input."""
    supplied = context.get("answer_packet")
    if not isinstance(supplied, dict):
        raise StageContractError(
            "composer",
            "answer_packet is required",
            context,
        )
    packet = dict(supplied)
    for key in (
        "explanation_frame",
        "explain_requested",
        "stop_reason",
    ):
        if key in context and key not in packet:
            packet[key] = context[key]
    return packet
