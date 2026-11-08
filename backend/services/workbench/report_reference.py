"""Owner-checked, bounded references to an already completed workbench report.

These excerpts are context for a question, not newly accepted experimental evidence.
"""
from __future__ import annotations

import json

from .contracts import AnalysisReport
from .materials import WorkbenchError


def _unique_ids(values, *, field):
    if not isinstance(values, (list, tuple)) or len(values) > 40:
        raise WorkbenchError(f"Invalid {field}")
    if any(not isinstance(value, str) or not value or len(value) > 200 for value in values):
        raise WorkbenchError(f"Invalid {field}")
    return tuple(dict.fromkeys(values))


def _short(value, limit=1600):
    rendered = json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value
    return rendered[:limit] + ("…" if len(rendered) > limit else "")


def resolve_report_reference(service, owner, workspace_id, report_id, *, finding_ids=(), evidence_unit_ids=()):
    """Resolve IDs against a saved report; never accept client-supplied report prose."""
    if not isinstance(report_id, str) or not report_id.strip():
        raise WorkbenchError("A completed source report is required")
    selected_findings = _unique_ids(finding_ids, field="finding_ids")
    selected_units = _unique_ids(evidence_unit_ids, field="evidence_unit_ids")
    stored = service.get_report(owner, workspace_id, report_id)
    if stored.get("status") != "completed" or not stored.get("report"):
        raise WorkbenchError("Source report is not completed", 409, "SOURCE_REPORT_NOT_READY")
    report = AnalysisReport.model_validate(stored["report"])
    if report.workspace_id != workspace_id or report.report_id != report_id:
        raise WorkbenchError("Source report does not belong to this workspace", 409, "SOURCE_REPORT_MISMATCH")
    findings = {item.id: item for item in (*report.overview.conclusions, *report.findings)}
    if any(fid not in findings for fid in selected_findings):
        raise WorkbenchError("Unknown source finding", 422, "UNKNOWN_SOURCE_FINDING")
    if any(uid not in report.evidence_index for uid in selected_units):
        raise WorkbenchError("Unknown source evidence", 422, "UNKNOWN_SOURCE_EVIDENCE")
    if selected_findings:
        focus = [findings[fid] for fid in selected_findings]
    elif selected_units:
        focus = [item for item in findings.values() if set(item.evidence_unit_ids).intersection(selected_units)]
    else:
        focus = list(findings.values())
        focus = focus[:12]
    units = list(dict.fromkeys((*selected_units, *(uid for item in focus for uid in item.evidence_unit_ids))))
    if not selected_findings and not selected_units:
        units = units[:20]
    elif len(units) > 40:
        raise WorkbenchError("Too many source evidence entries", 422, "SOURCE_CONTEXT_TOO_LARGE")
    reference = {
        "report_id": report_id,
        "source_question": _short(report.input_scope.get("question", ""), 800),
        "status": report.status,
        "overview": {
            "scope_summary": _short(report.overview.scope_summary, 1200),
            "unresolved_questions": [_short(value, 500) for value in report.overview.unresolved_questions[:12]],
        },
        "context_role": "prior_interpretation_not_new_evidence",
        "findings": [{"id": item.id, "statement": _short(item.statement, 1200),
                      "claim_type": item.claim_type, "conditions": list(item.conditions)[:8],
                      "limitations": list(item.limitations)[:8],
                      "material_ids": list(item.material_ids),
                      "evidence_unit_ids": list(item.evidence_unit_ids)} for item in focus],
        "evidence": [{"evidence_unit_id": uid, "source_kind": report.evidence_index[uid].source_kind,
                      "material_ids": list(report.evidence_index[uid].material_ids),
                      "source_locators": list(report.evidence_index[uid].source_locators)[:4],
                      "content_excerpt": _short(report.evidence_index[uid].content, 700),
                      "limitations": list(report.evidence_index[uid].limitations)[:8]}
                     for uid in units],
        "positive_references": [{"id": item.id, "title": _short(item.title, 400),
                                 "evidence_unit_ids": list(item.evidence_unit_ids),
                                 "comparable_aspects": list(item.comparable_aspects)[:8],
                                 "key_differences": list(item.key_differences)[:8]}
                                for item in report.positive_references[:20]],
        "implications": [{"id": item.id, "statement": _short(item.statement, 800),
                          "finding_ids": list(item.finding_ids),
                          "unresolved_question": _short(item.unresolved_question, 500),
                          "suggested_method": _short(item.suggested_method, 500),
                          "discriminating_results": _short(item.discriminating_results, 500),
                          "conditions": list(item.conditions)[:8]}
                         for item in report.implications[:12]],
        "methods_and_limits": {
            "executed_methods": [_short(item, 800) for item in report.methods_and_limits.executed_methods[:20]],
            "limitations": [_short(value, 500) for value in report.methods_and_limits.limitations[:20]],
        },
        "truncated": not (selected_findings or selected_units) and
                     (len(findings) > len(focus) or len(report.evidence_index) > len(units)
                      or len(report.positive_references) > 20 or len(report.implications) > 12
                      or len(report.methods_and_limits.executed_methods) > 20
                      or len(report.methods_and_limits.limitations) > 20),
    }
    if report.paper_analysis is not None:
        reference['paper_analysis'] = {
            'summary': report.paper_analysis.summary,
            'methods': [item.model_dump(mode='json') for item in report.paper_analysis.methods],
            'conclusion': report.paper_analysis.conclusion,
            'gaps': report.paper_analysis.gaps,
            'charts': [dict(title=chart.title, x_label=chart.x_label, y_label=chart.y_label,
                           treatment=chart.treatment, conditions=chart.conditions, caption=chart.caption,
                           points=[point.model_dump() for point in chart.points[:12]])
                       for chart in report.paper_analysis.charts],
        }
    if not selected_findings and not selected_units:
        # Automatically chosen excerpts must fit the same budget as small
        # reports. Keep the original artifact intact and declare omissions.
        collections = [reference["findings"], reference["evidence"],
                       reference["positive_references"], reference["implications"],
                       reference["methods_and_limits"]["executed_methods"],
                       reference["methods_and_limits"]["limitations"],
                       reference["overview"]["unresolved_questions"]]
        while len(json.dumps(reference, ensure_ascii=False, separators=(",", ":"))) > 28000:
            removable = [items for items in collections if len(items) > (
                1 if items is reference["findings"] or items is reference["evidence"] else 0)]
            if not removable:
                break
            largest = max(removable, key=lambda items: len(json.dumps(items, ensure_ascii=False)))
            largest.pop()
            reference["truncated"] = True
    if len(json.dumps(reference, ensure_ascii=False, separators=(",", ":"))) > 28000:
        raise WorkbenchError("Selected report context is too large", 422, "SOURCE_CONTEXT_TOO_LARGE")
    return reference


def followup_question(messages, reference):
    """Make the existing last-message assistant path aware of recent dialogue and report."""
    if not isinstance(messages, list) or not messages:
        raise WorkbenchError("A follow-up question is required")
    latest = messages[-1]
    if not isinstance(latest, dict) or latest.get("role") != "user":
        raise WorkbenchError("The latest message must be a user question")
    question = str(latest.get("content") or "").strip()
    if not question or len(question) > 8000:
        raise WorkbenchError("Invalid follow-up question")
    history = []
    for item in messages[:-1][-6:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            continue
        content = str(item.get("content") or "").strip()
        if content:
            history.append({"role": item["role"], "content": content[:1500]})
    context = json.dumps(reference, ensure_ascii=False, separators=(",", ":"))
    if len(context) > 30000:
        raise WorkbenchError("Source report context is too large", 422, "SOURCE_CONTEXT_TOO_LARGE")
    return ("Use the server-checked report excerpt and recent conversation to answer the question in English. "
            "Report findings and prior answers are interpretations, not original experimental records. "
            "Distinguish report statements, experimental observations and new inferences; "
            "do not present unlisted sources or conclusions as verified.\n"
            f"Report excerpt: {context}\nRecent conversation: {json.dumps(history, ensure_ascii=False)}\nQuestion: {question}")
