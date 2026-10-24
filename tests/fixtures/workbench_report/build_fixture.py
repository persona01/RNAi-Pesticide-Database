"""Print the deterministic artifact to stdout; no DB, model, or filesystem writes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))

from services.ai_assistant.answer_packet import build_answer_packet, evidence_uses_from_judge
from services.ai_assistant.contracts import ComposerOutput, EvidenceItem, JudgeOutput, Task, WorkflowResult
from services.workbench.contracts import InputSnapshot
from services.workbench.report import build_report_artifact


def load_fixture():
    payload = json.loads(Path(__file__).with_name("input.json").read_text(encoding="utf-8"))
    snapshot = InputSnapshot.model_validate(payload["snapshot"])
    evidence = tuple(EvidenceItem.model_validate(e) for e in payload["evidence"])
    task = Task(id="task-1", question=snapshot.question, goal="Fixture contract verification")
    judge = JudgeOutput.model_validate({"tasks": [{"task_id": task.id, "enough": False,
        "accepted_evidence_ids": [e.id for e in evidence], "missing_question_parts": ["真实完整序列证据"]}]})
    packet = build_answer_packet(question=snapshot.question, tasks={task.id: task}, evidence=evidence,
        uses=evidence_uses_from_judge(evidence, judge), report_mode=True)
    unit_evidence = {a.metadata["evidence_unit_id"]: a.evidence_id for a in packet.facts}
    claims = [{"claim": f["statement"], "evidence_ids": list(dict.fromkeys(unit_evidence[u] for u in f["evidence_unit_ids"]))}
              for f in payload["draft"]["findings"]]
    output = ComposerOutput.model_validate({"answer": "合成契约示例；见结构化报告。", "claims": claims,
        "confidence": "low", "report": payload["draft"]})
    result = WorkflowResult.model_validate({"request_id": snapshot.report_id, "question": snapshot.question,
        "terminal": "answer", "tasks": [task], "compiled_tool_calls": [], "evidence": evidence,
        "judge": judge, "answer": output, "answer_packet": packet, "rounds": [], "timings": {},
        "stop_reason": "fixture_only", "session_state": {"session_id": snapshot.report_id}})
    return snapshot, result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    snapshot, result = load_fixture()
    print(json.dumps(build_report_artifact(snapshot, result), ensure_ascii=False, indent=2))
