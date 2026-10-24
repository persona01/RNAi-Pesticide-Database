"""Resolve owner-checked sequence records for one ordinary assistant request."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .contracts import InputSnapshot, Material
from .materials import WorkbenchError
from .service import AnalysisRuntime


@dataclass(frozen=True)
class ChatSequenceRuntime(AnalysisRuntime):
    @property
    def sequence_chat(self):
        return True

    @property
    def selected_rna_class(self):
        return self.snapshot.materials[0].normalized["records"][0]["rna_class"]

    def planner_view(self):
        return {
            "workspace_id": self.workspace_id,
            "selected_sequences": [
                {"material_id": material.id, "record_id": material.normalized["records"][0]["record_id"],
                 "length_nt": material.normalized["records"][0]["length"],
                 "rna_class": material.normalized["records"][0]["rna_class"],
                 "class_source": material.normalized["records"][0]["class_source"]}
                for material in self.snapshot.materials
            ],
        }


def resolve_chat_sequences(service, owner, workspace_id, refs, session_key):
    if (not isinstance(refs, list) or len(refs) != 1
            or any(not isinstance(ref, dict) or set(ref) != {"material_id", "record_id", "content_hash"}
                   for ref in refs)):
        raise WorkbenchError("Invalid sequence references")
    workspace = service.get_workspace(owner, workspace_id)
    by_id = {item["id"]: item for item in workspace["state"]["materials"]}
    materials = []
    seen = set()
    for ref in refs:
        material_id, record_id, version = (ref[key] for key in ("material_id", "record_id", "content_hash"))
        if (not all(isinstance(value, str) and 0 < len(value) <= 200
                    for value in (material_id, record_id, version))
                or (material_id, record_id) in seen):
            raise WorkbenchError("Invalid sequence references")
        seen.add((material_id, record_id))
        original = by_id.get(material_id)
        if original is None or original.get("kind") != "sequence":
            raise WorkbenchError("Sequence record not found", 404, "NOT_FOUND")
        if original.get("content_hash") != version:
            raise WorkbenchError("Sequence changed; select it again", 409, "MATERIAL_CHANGED")
        records = original.get("normalized", {}).get("records", ())
        record = next((item for item in records if item.get("record_id") == record_id), None)
        if record is None:
            raise WorkbenchError("Sequence record not found", 404, "NOT_FOUND")
        virtual_id = f"{material_id}#{record_id}"
        materials.append(Material(
            id=virtual_id, kind="sequence", title=original.get("title", "Sequence"),
            source={"format": "plain", "raw_text": record["sequence"]},
            content_hash=version, normalized={"records": [record], "origin_material_id": material_id},
        ))
    snapshot = InputSnapshot(
        workspace_id=workspace_id, report_id=session_key, revision=workspace["revision"],
        materials=tuple(materials), created_at=datetime.now(timezone.utc).isoformat(),
    )
    return ChatSequenceRuntime(
        snapshot=snapshot, owner_session_id=owner,
        material_reader=lambda context, material_id: context.materials[material_id],
    )
