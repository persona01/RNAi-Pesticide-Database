from __future__ import annotations

import json

from pydantic import ValidationError

from .contracts import JudgeOutput, StageContractError
from .reason_mapping import to_judge_reason


def _sanitize_judge_raw(raw):
    if not isinstance(raw, dict):
        return raw
    tasks = raw.get("tasks")
    if not isinstance(tasks, list):
        return raw
    sanitized_tasks = []
    for task in tasks:
        if not isinstance(task, dict):
            sanitized_tasks.append(task)
            continue
        rejected = task.get("rejected_evidence")
        if not isinstance(rejected, list):
            sanitized_tasks.append(task)
            continue
        sanitized_rejected = []
        for item in rejected:
            if not isinstance(item, dict):
                sanitized_rejected.append(item)
                continue
            patched = dict(item)
            patched["reason_code"] = to_judge_reason(patched.get("reason_code"))
            sanitized_rejected.append(patched)
        patched_task = dict(task)
        patched_task["rejected_evidence"] = sanitized_rejected
        sanitized_tasks.append(patched_task)
    patched_raw = dict(raw)
    patched_raw["tasks"] = sanitized_tasks
    return patched_raw


class Judge:
    def __init__(self, llm_call):
        self.llm_call = llm_call

    def run(self, context: dict) -> tuple[JudgeOutput, dict]:
        schema = JudgeOutput.model_json_schema()
        raw = self.llm_call("judge", [
            {
                "role": "system",
                "content": (
                    "You are v16 Judge. Return JSON matching schema. Judge task coverage only. "
                    "Use exact evidence ids. Arrays only for collection fields. "
                    "Never output tools, params, SQL, or answer text. "
                    "Rejected evidence is not answer evidence; use it only for missing parts or rejection reasons. "
                    "If one task has accepted evidence and another has rejected evidence, keep accepted task enough and reject only failed parts.\n"
                    "Tool path warnings are advisory; do not reject solely because of a warning. "
                    "Accept evidence if facts cover the task; otherwise mark only the missing part.\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ])
        raw = _sanitize_judge_raw(raw)
        try:
            return JudgeOutput.model_validate(raw), raw
        except ValidationError as exc:
            raise StageContractError("judge", str(exc), raw) from exc
