from __future__ import annotations

from collections import defaultdict

from .contracts import EvidenceBundle, EvidenceItem, JudgeOutput


def derive_evidence_bundle(
    accepted: list[EvidenceItem],
    judge: JudgeOutput,
) -> EvidenceBundle | None:
    task_ids = {item.task_id for item in accepted}
    if len(task_ids) < 2 and len(accepted) < 4:
        return None
    facts = defaultdict(list)
    coverage = defaultdict(set)
    for item in accepted:
        facts[item.task_id].append({
            "evidence_id": item.id,
            "summary": item.summary,
            "facts": item.facts,
        })
        coverage[item.task_id].update(item.executed_tables)
    return EvidenceBundle(
        tasks={key: tuple(value) for key, value in facts.items()},
        coverage={key: tuple(sorted(value)) for key, value in coverage.items()},
        limitations=judge.uncovered_question_parts,
    )
