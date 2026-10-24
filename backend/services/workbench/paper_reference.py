"""Bounded, owner-checked paper extraction context for workbench questions."""
from __future__ import annotations

import json

from .materials import WorkbenchError, normalize_reader_status
from .report_reference import followup_question


def resolve_paper_reference(service, owner, workspace_id, material_id):
    workspace = service.get_workspace(owner, workspace_id)
    materials = workspace.get("state", {}).get("materials", [])
    material = next((item for item in materials if item.get("id") == material_id), None)
    if not material or material.get("kind") != "paper":
        raise WorkbenchError("Paper material not found in this workspace", 404, "NOT_FOUND")
    submission_id = material.get("source", {}).get("submission_id")
    if type(submission_id) is not int or submission_id < 1:
        raise WorkbenchError("Invalid paper reference", 422, "INVALID_PAPER_REFERENCE")
    result = service.reader_entities(submission_id, owner)
    if not result or normalize_reader_status(result.get("status")) != "completed":
        raise WorkbenchError("Paper extraction is not completed", 409, "PAPER_NOT_READY")
    rows = result.get("rows") or []
    if not rows:
        raise WorkbenchError("Paper extraction has no saved evidence entries", 409, "PAPER_NOT_READY")
    excerpts = []
    for row in rows[:12]:
        entry = {
            "evidence_variant_id": row.get("evidence_variant_id"),
            "entry_id": row.get("entry_id"),
            "category": row.get("category"),
            "rna_sequence": row.get("rna_sequence"),
            "sequence_status": row.get("sequence_status"),
            "target_genes": row.get("target_genes"),
            "validation_status": row.get("validation_status"),
            "source_pages": row.get("source_pages"),
            "record": row.get("record"),
        }
        rendered = json.dumps(entry, ensure_ascii=False, default=str)
        excerpts.append(rendered[:1800] + ("…" if len(rendered) > 1800 else ""))
    return {
        "workspace_id": workspace_id,
        "material_id": material_id,
        "submission_id": submission_id,
        "title": str(material.get("title") or "")[:200],
        "status": result["status"],
        "context_role": "saved_reader_extraction_not_manually_verified",
        "entries": excerpts,
        "truncated": bool(result.get("has_more") or len(rows) > 12),
    }


def paper_followup_question(messages, reference):
    question = followup_question(messages, reference)
    return question.replace("已完成分析报告摘录", "已保存论文提取结果").replace(
        "报告发现和此前回答是解释，不等同于原始实验记录",
        "论文提取结果由自动处理生成，尚未经人工核实；此前回答也不等同于原始实验记录",
    ).replace("报告摘录：", "论文提取结果：")
