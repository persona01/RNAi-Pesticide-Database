"""Build the report's source index from accepted FactAtoms, with no query access."""
from __future__ import annotations

from services.ai_assistant.answer_packet import build_answer_packet, evidence_uses_from_judge
from services.ai_assistant.contracts import AnswerPacket, WorkflowResult, role_supports_answer

from .contracts import EvidenceIndexEntry, InputSnapshot


def accepted_packet(result: WorkflowResult) -> AnswerPacket:
    items = {e.id: e for e in result.evidence}
    tasks = {t.id: t for t in result.tasks}
    if len(items) != len(result.evidence) or len(tasks) != len(result.tasks):
        raise ValueError("duplicate execution or task IDs")
    judgement_ids = [j.task_id for j in result.judge.tasks]
    if len(judgement_ids) != len(set(judgement_ids)):
        raise ValueError("duplicate task judgements")
    for judgement in result.judge.tasks:
        if judgement.task_id not in tasks:
            raise ValueError("Judge references unknown task")
        for evidence_id in judgement.accepted_evidence_ids:
            item = items.get(evidence_id)
            if item is None or item.task_id != judgement.task_id:
                raise ValueError("unknown or cross-task accepted evidence")
            if not item.is_valid or not role_supports_answer(item.evidence_role):
                raise ValueError("invalid or binding evidence cannot support a report")
    packet = build_answer_packet(
        question=result.question, tasks=tasks, evidence=result.evidence,
        uses=evidence_uses_from_judge(result.evidence, result.judge),
        limitations=result.answer_packet.limitations if result.answer_packet else (),
        report_mode=True,
    )
    if result.answer_packet is not None:
        expected, supplied = packet.model_dump(mode="json"), result.answer_packet.model_dump(mode="json")
        for collection, key in (("facts", "id"), ("uses", "evidence_id"), ("tasks", "id")):
            expected[collection] = sorted(expected[collection], key=lambda x: x[key])
            supplied[collection] = sorted(supplied[collection], key=lambda x: x[key])
        if supplied != expected:
            raise ValueError("answer_packet differs from accepted immutable execution evidence")
    return packet


def build_evidence_index(packet: AnswerPacket, snapshot: InputSnapshot) -> dict[str, EvidenceIndexEntry]:
    accepted = {(u.evidence_id, u.task_id) for u in packet.uses
                if u.disposition == "accepted" and u.role in {"answer", "enrichment"}}
    selected = {m.id: m for m in snapshot.materials}
    index: dict[str, EvidenceIndexEntry] = {}
    atom_ids: set[str] = set()
    for atom in packet.facts:
        if atom.id in atom_ids:
            raise ValueError("duplicate fact atom ID")
        atom_ids.add(atom.id)
        if (atom.evidence_id, atom.task_id) not in accepted:
            raise ValueError("fact is not backed by accepted EvidenceUse")
        meta = dict(atom.metadata)
        if meta.get("scope_only") or meta.get("projection_only"):
            continue
        if not set(meta.get("material_ids", ())).issubset(selected):
            raise ValueError("evidence references an unselected material")
        hashes = meta.get("material_hashes", {})
        for mid in meta.get("material_ids", ()):
            if hashes.get(mid) != selected[mid].content_hash:
                raise ValueError("evidence material hash does not match snapshot")
            version = selected[mid].normalized.get("result_version")
            if selected[mid].kind == "paper" and version and meta.get("material_version") != version:
                raise ValueError("Reader result version does not match snapshot")
        def check_locator(value):
            if isinstance(value, dict):
                if "material_id" in value and value["material_id"] not in meta.get("material_ids", ()):
                    raise ValueError("source locator references undeclared or unselected material")
                for child in value.values():
                    check_locator(child)
            elif isinstance(value, (list, tuple)):
                for child in value:
                    check_locator(child)
        check_locator(meta.get("source_locators", ()))
        check_locator(meta.get("source_details", ()))
        unit_id = meta.pop("evidence_unit_id", None)
        if not unit_id:
            raise ValueError("fact has no stable evidence unit ID")
        meta.pop("scope_only", None)
        entry = EvidenceIndexEntry(
            evidence_unit_id=unit_id, evidence_id=atom.evidence_id,
            evidence_ids=(atom.evidence_id,), fact_atom_ids=(atom.id,), task_id=atom.task_id,
            content=atom.value, **meta,
            executions=({"evidence_id": atom.evidence_id, "task_id": atom.task_id,
                         "parameters": meta.get("parameters", {}),
                         "retrieved_at": meta.get("retrieved_at") or snapshot.created_at},),
        )
        if unit_id in index:
            previous = index[unit_id]
            # A unit may be fetched more than once, but its scientific content
            # cannot change behind the same stable ID.
            excluded = {"evidence_id", "evidence_ids", "fact_atom_ids", "task_id",
                        "parameters", "executions", "retrieved_at"}
            def scientific_content(value):
                payload = value.model_dump(exclude=excluded)
                if isinstance(payload["content"], dict):
                    volatile = {"retrieved_at"} if value.source_kind == "computation" else {"retrieved_at", "parameters"}
                    payload["content"] = {k: v for k, v in payload["content"].items() if k not in volatile}
                return payload
            left, right = scientific_content(previous), scientific_content(entry)
            merged_content = previous.content
            merged_limits = previous.limitations
            if (previous.tool == entry.tool == 'material_evidence_query'
                    and isinstance(left.get('content'), dict) and isinstance(right.get('content'), dict)):
                # Different field projections of the same frozen record have
                # the same identity. Merge only compatible observed fields;
                # source, version, conditions and all other metadata must agree.
                left_data = left['content'].pop('data', {})
                right_data = right['content'].pop('data', {})
                left.pop('limitations', None)
                right.pop('limitations', None)
                left['content'].pop('limitations', None)
                right['content'].pop('limitations', None)
                if (left != right or not isinstance(left_data, dict) or not isinstance(right_data, dict)
                        or any(left_data[key] != right_data[key] for key in left_data.keys() & right_data.keys())):
                    raise ValueError("conflicting content for stable evidence unit ID")
                merged_limits = tuple(dict.fromkeys((*previous.limitations, *entry.limitations)))
                merged_content = {**previous.content, 'data': {**left_data, **right_data},
                                  'limitations': list(merged_limits)}
            elif left != right:
                raise ValueError("conflicting content for stable evidence unit ID")
            entry = EvidenceIndexEntry.model_validate({
                **previous.model_dump(mode="json"),
                "evidence_ids": tuple(dict.fromkeys((*previous.evidence_ids, atom.evidence_id))),
                "fact_atom_ids": (*previous.fact_atom_ids, atom.id),
                "executions": (*previous.executions, *entry.executions),
                "content": merged_content,
                "limitations": merged_limits,
            })
        index[unit_id] = entry
    return index
