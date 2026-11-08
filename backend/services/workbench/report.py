"""One report interpretation, deterministic source/graph/Markdown projections."""
from __future__ import annotations

import json
import hashlib
from typing import Any

from services.ai_assistant.contracts import AnswerPacket, ComposerOutput, WorkflowResult
from .contracts import (
    AnalysisReport, EvidenceIndexEntry, InputSnapshot, MethodsAndLimits, Overview, ReportDraft,
)
from .evidence_index import accepted_packet, build_evidence_index
from .network import project_network, referenced_evidence_closure
from .paper_analysis import PaperAnalysis, build_effect_charts, extracted_report_data, METHOD_LABELS
from .experiment_analysis import ExperimentAnalysis


def validate_report_draft(
    draft: ReportDraft, index: dict[str, EvidenceIndexEntry], snapshot: InputSnapshot,
) -> set[str]:
    """Validate the normalized report's source links and graph-facing structure."""
    materials = {m.id for m in snapshot.materials}
    requests = {r.id: r for r in snapshot.requests}
    findings = (*draft.overview.conclusions, *draft.findings)
    objects = (*findings, *draft.positive_references, *draft.implications)
    ids = [o.id for o in objects]
    if len(ids) != len(set(ids)):
        raise ValueError("report item IDs must be unique")
    used: set[str] = set()
    for item in (*findings, *draft.positive_references):
        unit_ids = set(item.evidence_unit_ids)
        if not unit_ids.issubset(index):
            unknown = sorted(unit_ids - set(index))
            raise ValueError(
                "report cites unknown or unaccepted evidence unit: "
                + json.dumps(unknown[:8], ensure_ascii=False)
            )
        if not set(item.material_ids).issubset(materials):
            raise ValueError("report references unselected material")
        used.update(unit_ids)
    for finding in findings:
        if not set(finding.request_ids).issubset(requests):
            raise ValueError("finding references unselected local request")
        if any(requests[r].material_id not in finding.material_ids for r in finding.request_ids):
            raise ValueError("finding request must reference its owning material")
        kinds = {index[uid].source_kind for uid in finding.evidence_unit_ids}
        if finding.claim_type == "computed_relation" and "computation" not in kinds:
            raise ValueError("computed finding requires computation evidence")
        if finding.claim_type == "reported_result" and not kinds.intersection({"reader", "database"}):
            raise ValueError("reported finding requires experimental source evidence")
    for case in draft.positive_references:
        used.update(case.evidence_unit_ids)
    finding_ids = {f.id for f in draft.findings}
    for implication in draft.implications:
        if not set(implication.finding_ids).issubset(finding_ids):
            raise ValueError("implication references missing joint finding")
    return used


def validate_report_output(output: ComposerOutput, packet: AnswerPacket, snapshot: InputSnapshot) -> None:
    if output.report is None:
        raise ValueError("report mode requires structured report")
    index = build_evidence_index(packet, snapshot)
    draft = _normalize_report_draft(output.report, index, snapshot)
    validate_report_draft(draft, index, snapshot)


def _normalize_report_draft(
    draft: ReportDraft, index: dict[str, EvidenceIndexEntry], snapshot: InputSnapshot,
) -> ReportDraft:
    """Repair model-generated cross-references locally; discard only unusable items."""
    materials = {m.id for m in snapshot.materials}
    requests = {r.id: r for r in snapshot.requests}
    used_ids: set[str] = set()
    finding_id_map: dict[str, str] = {}

    def unique_id(raw: str, kind: str, ordinal: int) -> str:
        candidate = raw.strip() if isinstance(raw, str) else ""
        if not candidate or candidate in used_ids:
            candidate = f"{kind}-{ordinal}"
        base, suffix = candidate, 2
        while candidate in used_ids:
            candidate = f"{base}-{suffix}"
            suffix += 1
        used_ids.add(candidate)
        return candidate

    def normalize_findings(items, kind, *, linkable=False):
        normalized = []
        for ordinal, item in enumerate(items, 1):
            unit_ids = tuple(dict.fromkeys(uid for uid in item.evidence_unit_ids if uid in index))
            if not unit_ids:
                continue
            material_ids = tuple(dict.fromkeys(mid for mid in item.material_ids if mid in materials))
            request_ids = tuple(dict.fromkeys(
                rid for rid in item.request_ids
                if rid in requests and requests[rid].material_id in material_ids
            ))
            kinds = {index[uid].source_kind for uid in unit_ids}
            if item.claim_type == "computed_relation" and "computation" not in kinds:
                continue
            if item.claim_type == "reported_result" and not kinds.intersection({"reader", "database"}):
                continue
            limitations = item.limitations
            if item.claim_type == "hypothesis" and not limitations:
                limitations = ("该项为假设，尚需进一步实验验证。",)
            new_id = unique_id(item.id, kind, ordinal)
            normalized.append(item.model_copy(update={
                "id": new_id,
                "evidence_unit_ids": unit_ids,
                "material_ids": material_ids,
                "request_ids": request_ids,
                "limitations": limitations,
            }))
            if linkable:
                finding_id_map.setdefault(item.id, new_id)
        return tuple(normalized)

    conclusions = normalize_findings(draft.overview.conclusions, "conclusion")
    findings = normalize_findings(draft.findings, "finding", linkable=True)

    positive_references = []
    for ordinal, case in enumerate(draft.positive_references, 1):
        unit_ids = tuple(dict.fromkeys(uid for uid in case.evidence_unit_ids if uid in index))
        eligible = []
        for unit_id in unit_ids:
            entry = index[unit_id]
            if (entry.source_kind not in {"reader", "database"} or entry.positive_basis is None
                    or not entry.source_locators or not entry.conditions or entry.subject_ref is None):
                continue
            material_ids = tuple(dict.fromkeys(mid for mid in case.material_ids if mid in materials))
            eligible.append((unit_id, entry, material_ids))
        for unit_ordinal, (unit_id, entry, material_ids) in enumerate(eligible, 1):
            reference_id = case.id if len(eligible) == 1 else f"{case.id}-{unit_ordinal}"
            positive_references.append(case.model_copy(update={
                "id": unique_id(reference_id, "positive-reference", ordinal),
                "title": case.title or entry.subject_ref.object_id,
                "evidence_unit_ids": (unit_id,),
                "material_ids": material_ids,
            }))

    findings_by_id = {item.id for item in findings}
    implications = []
    for ordinal, item in enumerate(draft.implications, 1):
        linked = tuple(dict.fromkeys(
            mapped for raw in item.finding_ids
            if (mapped := finding_id_map.get(raw, raw)) in findings_by_id
        ))
        if (not linked or not item.statement.strip() or not item.unresolved_question.strip()
                or not item.suggested_method.strip() or not item.discriminating_results.strip()
                or not item.conditions):
            continue
        implications.append(item.model_copy(update={
            "id": unique_id(item.id, "implication", ordinal),
            "finding_ids": linked,
        }))

    overview = draft.overview.model_copy(update={
        "scope_summary": draft.overview.scope_summary or "分析范围见本次输入快照。",
        "conclusions": conclusions,
    })
    return draft.model_copy(update={
        "overview": overview,
        "findings": findings,
        "positive_references": tuple(positive_references),
        "implications": tuple(implications),
    })


def assemble_report(snapshot: InputSnapshot | dict, result: WorkflowResult) -> AnalysisReport:
    """B calls this before persistence, including terminal=insufficient.

    Runtime cancellation/deadlines belong to B. A failed WorkflowResult is never
    turned into a completed scientific report here.
    """
    snapshot = InputSnapshot.model_validate(snapshot)
    if result.terminal == "error" or result.failure is not None:
        raise ValueError("failed workflow cannot be assembled as a completed report")
    if result.question != snapshot.question:
        raise ValueError("workflow question does not match the input snapshot")
    if result.request_id != snapshot.report_id:
        raise ValueError("workflow run does not match the report snapshot")
    packet = accepted_packet(result)
    index = build_evidence_index(packet, snapshot)
    draft = result.answer.report
    if draft is not None:
        draft = _normalize_report_draft(draft, index, snapshot)
    no_results = (
        not index or result.terminal == "insufficient"
        or (draft is not None and not draft.overview.conclusions and not draft.findings
            and not draft.positive_references and not draft.implications
            and draft.paper_analysis is None and draft.experiment_analysis is None)
    )
    if no_results:
        if draft is not None:
            draft = draft.model_copy(update={
                "overview": draft.overview.model_copy(update={"conclusions": ()}),
                "findings": (), "positive_references": (), "implications": (),
            })
        unresolved = tuple(dict.fromkeys(
            (*result.judge.uncovered_question_parts,
             *(part for task in result.judge.tasks for part in task.missing_question_parts),
             *(r.text for r in snapshot.requests), *((snapshot.question,) if snapshot.question else ()))
        ))
        draft = ReportDraft(overview=Overview(
            scope_summary="本次范围包含所选材料、局部请求与总请求；尚无足够的已接受证据形成结论。",
            unresolved_questions=unresolved,
        ))
        selected_index: dict[str, EvidenceIndexEntry] = {}
        status = "insufficient_evidence"
    else:
        if draft is None:
            raise ValueError("report workflow returned no structured report")
        used = validate_report_draft(draft, index, snapshot)
        if draft.paper_analysis is not None:
            used.update(uid for uid, entry in index.items() if entry.source_kind == 'reader')
        # An experiment report is built from the submitted record itself, so its
        # own evidence entries belong in the index even when no finding cites them.
        if draft.experiment_analysis is not None:
            used.update(uid for uid, entry in index.items() if entry.source_kind == 'user_material')
        selected_index = referenced_evidence_closure(index, used)
        status = "partial" if draft.overview.unresolved_questions or result.judge.uncovered_question_parts or any(
            not t.enough for t in result.judge.tasks
        ) else "supported"
    executed = tuple({
        "evidence_id": e.id, "tool": e.tool, "parameters": e.source_params,
        "status": e.status, "elapsed_ms": e.elapsed_ms,
        "executed_tables": list(e.executed_tables), "origin": e.origin,
        "retrieved_at": snapshot.created_at,
        "reason_code": e.reason_code,
        "lineage": {"task_id": e.task_id, "tool_call_id": e.tool_call_id},
        "warnings": list(e.facts.get("warnings") or ()),
    } for e in result.evidence if e.origin == "executed")
    limits = tuple(dict.fromkeys((
        *packet.limitations, *result.answer.limitations, *draft.limitations,
        *(x for entry in selected_index.values() for x in entry.limitations),
        *(x for e in result.evidence for x in e.facts.get("warnings", ())),
        "网络布局距离、弹力与节点大小仅用于展示，不表示生物学相似度、药效或可信度。",
        "检索缺失不代表生物学不存在；序列相似性不能单独证明真实脱靶或药效。",
        *(("当前证据不足；未生成阳性参照、联合发现或研究建议。",) if no_results else ()),
    )))
    return AnalysisReport(
        report_id=snapshot.report_id, workspace_id=snapshot.workspace_id, status=status,
        input_scope=snapshot.planner_view(), overview=draft.overview,
        positive_references=draft.positive_references, findings=draft.findings,
        implications=draft.implications,
        methods_and_limits=MethodsAndLimits(executed_methods=executed,
            search_results=tuple({"statement": c.claim, "evidence_ids": list(c.evidence_ids)} for c in result.answer.claims
                if set(c.evidence_ids).issubset({a.evidence_id for a in packet.facts if a.metadata.get("scope_only")}))
                if no_results else (),
            suggested_methods=tuple(dict.fromkeys(i.suggested_method for i in draft.implications)), limitations=limits),
        evidence_index=selected_index,
        network=project_network(snapshot, selected_index, draft.positive_references),
        paper_analysis=(PaperAnalysis(**draft.paper_analysis.model_dump(),
            charts=build_effect_charts(extracted_report_data(snapshot)))
            if draft.paper_analysis is not None and not no_results else None),
        experiment_analysis=(ExperimentAnalysis(**draft.experiment_analysis.model_dump())
            if draft.experiment_analysis is not None and not no_results else None),
    )


def evidence_drawer(report: AnalysisReport, unit_id: str) -> dict[str, Any]:
    entry = report.evidence_index[unit_id]
    supported = [f.id for f in (*report.overview.conclusions, *report.findings)
                 if unit_id in f.evidence_unit_ids]
    return {**entry.model_dump(mode="json"), "supported_finding_ids": supported,
            "node_ids": [n.id for n in report.network.nodes if unit_id in n.evidence_unit_ids],
            "edge_ids": [e.id for e in report.network.edges if unit_id in e.evidence_unit_ids]}


def paper_overview_title(paper: PaperAnalysis) -> str:
    """The section only promises charts when the server could build one."""
    return 'Paper overview and effect charts' if paper.charts else 'Paper overview'


def report_sections(report: AnalysisReport) -> list[dict]:
    """Five reusable UI sections; scientific metadata is read from the index."""
    if report.paper_analysis is not None:
        paper = report.paper_analysis
        return [
            {'id': 'paper_overview', 'title': paper_overview_title(paper),
             'summary': paper.summary, 'charts': [chart.model_dump(mode='json') for chart in paper.charts]},
            {'id': 'paper_methods', 'title': 'Experimental methods and assessment',
             'methods': [item.model_dump(mode='json') for item in paper.methods],
             'conclusion': paper.conclusion, 'gaps': paper.gaps},
        ]
    if report.experiment_analysis is not None:
        experiment = report.experiment_analysis
        return [{'id': 'experiment_overview', 'title': 'Experiment overview and assessment',
                 'summary': experiment.summary, 'conclusion': experiment.conclusion, 'gaps': experiment.gaps}]
    cases = [{**c.model_dump(mode="json"),
              "evidence": [evidence_drawer(report, uid) for uid in c.evidence_unit_ids]}
             for c in report.positive_references]
    return [
        {"id": "overview", "title": "分析对象与关键结论", "content": report.overview.model_dump(mode="json"),
         "input_scope": report.input_scope},
        {"id": "positive_references", "title": "阳性案例参照", "items": cases},
        {"id": "findings", "title": "联合分析发现", "items": [f.model_dump(mode="json") for f in report.findings]},
        {"id": "implications", "title": "设计与研究启示", "items": [i.model_dump(mode="json") for i in report.implications]},
        {"id": "methods_and_limits", "title": "方法、证据与限制", "content": report.methods_and_limits.model_dump(mode="json")},
    ]


def _text(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    # Escaping protects a saved Markdown reader from raw HTML in user/tool data.
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_markdown(report: AnalysisReport) -> str:
    """Render the validated artifact without a second LLM or text-to-graph pass."""
    if report.paper_analysis is not None:
        paper = report.paper_analysis
        cell = lambda value: _text(value).replace('|', '\\|').replace('\n', ' ')
        lines = ['# RNA Pesticide Paper Analysis', '', '## 1. ' + paper_overview_title(paper), '', _text(paper.summary)]
        for chart in paper.charts:
            lines.extend(['', f'### {chart.title}', '', _text(chart.treatment),
                          _text(chart.conditions), _text(chart.caption), '',
                          f'| {cell(chart.x_label)} | {cell(chart.y_label)} |', '| --- | --- |',
                          *(f'| {point.x:g} | {point.y:g} |' for point in chart.points)])
        lines.extend(['', '## 2. Experimental methods and assessment', '', '| Aspect | Methods | Assessment |', '| --- | --- | --- |'])
        lines.extend(f'| {METHOD_LABELS[row.aspect]} | {cell(row.description)} | {cell(row.evaluation)} |'
                     for row in paper.methods)
        lines.extend(['', '### Supported conclusion', '', _text(paper.conclusion),
                      '', '### Not established', '', _text(paper.gaps), ''])
        return '\n'.join(lines)
    if report.experiment_analysis is not None:
        experiment = report.experiment_analysis
        lines = ['# RNA Pesticide Experiment Analysis', '',
                 '## 1. Experiment overview and assessment', '', _text(experiment.summary),
                 '', '### Supported conclusion', '', _text(experiment.conclusion),
                 '', '### Not established', '', _text(experiment.gaps), '']
        return '\n'.join(lines)
    lines = ["# RNA 农药分析报告", "", f"报告：{_text(report.report_id)} · 状态：{report.status}",
             "", "## 1. 分析对象与关键结论", "", _text(report.overview.scope_summary),
             "", "本次输入：" + _text(report.input_scope)]

    def findings(items):
        for item in items:
            lines.extend(["", f"- [{item.claim_type}] {_text(item.statement)} " +
                          " ".join(f"[证据]({_evidence_anchor(uid)})" for uid in item.evidence_unit_ids),
                          "  条件：" + _text(item.conditions), "  限制：" + _text(item.limitations)])

    findings(report.overview.conclusions)
    lines.extend(["", "未解决问题：" + _text(report.overview.unresolved_questions), "", "## 2. 阳性案例参照", ""])
    if not report.positive_references:
        lines.append("在本次执行范围内未形成有充分依据的阳性案例参照；检索范围与缺口见第五部分。")
    for case in report.positive_references:
        entry = report.evidence_index[case.evidence_unit_ids[0]]
        lines.extend([f"- {_text(case.title)} [证据]({_evidence_anchor(entry.evidence_unit_id)})", "  阳性依据：" + _text(entry.positive_basis.model_dump(mode="json")),
                      "  条件：" + _text(entry.conditions), "  来源：" + _text(entry.source_locators),
                      "  可比之处：" + _text(case.comparable_aspects), "  关键差异：" + _text(case.key_differences)])
    lines.extend(["", "## 3. 联合分析发现", ""])
    findings(report.findings)
    if not report.findings:
        lines.append("尚无已接受证据支持的联合发现。")
    lines.extend(["", "## 4. 设计与研究启示", ""])
    for item in report.implications:
        lines.extend([f"- {_text(item.statement)}", "  条件：" + _text(item.conditions),
                      "  待解决问题：" + _text(item.unresolved_question),
                      "  建议方法（未执行）：" + _text(item.suggested_method),
                      "  可区分的结果：" + _text(item.discriminating_results)])
    if not report.implications:
        lines.append("当前不提出超出证据支持范围的研究建议。")
    lines.extend(["", "## 5. 方法、证据与限制", ""])
    for method in report.methods_and_limits.executed_methods:
        lines.append("- 实际执行：" + _text(method))
    for scope_result in report.methods_and_limits.search_results:
        lines.append("- 检索范围结果：" + _text(scope_result))
    for limit in report.methods_and_limits.limitations:
        lines.append("- " + _text(limit))
    for uid, entry in report.evidence_index.items():
        lines.extend(["", f"### {_evidence_anchor(uid)[1:]}", "", _text(entry.model_dump(mode="json"))])
    return "\n".join(lines) + "\n"


def _evidence_anchor(unit_id: str) -> str:
    return "#evidence-" + hashlib.sha256(unit_id.encode()).hexdigest()[:20]


def build_report_artifact(snapshot: InputSnapshot | dict, result: WorkflowResult) -> dict:
    report = assemble_report(snapshot, result)
    return {"report": report.model_dump(mode="json"), "evidence": {
                uid: evidence_drawer(report, uid) for uid in report.evidence_index},
            "network": report.network.model_dump(mode="json"),
            "sections": report_sections(report), "markdown": render_markdown(report),
            "workspace": {"current_anchor_refs": [n.object_ref.model_dump(mode="json")
                                                    for n in report.network.nodes if n.is_anchor]}}


def report_compat_fields(draft: ReportDraft, packet: AnswerPacket) -> dict:
    """Derive legacy chat wrappers from the sole model-generated report."""
    unit_evidence = {}
    for fact in packet.facts:
        uid = str(fact.metadata.get("evidence_unit_id") or "")
        if uid:
            # Evidence IDs are taken from server-produced fact provenance only.
            unit_evidence.setdefault(uid, set()).add(fact.evidence_id)
    claims = []
    for finding in (*draft.overview.conclusions, *draft.findings):
        ids = sorted({eid for uid in finding.evidence_unit_ids for eid in unit_evidence.get(uid, ())})
        if ids:
            claims.append({"claim": finding.statement, "evidence_ids": ids})
    return {"answer": draft.overview.scope_summary + ("\n" + "\n".join(
                item.statement for item in draft.overview.conclusions) if draft.overview.conclusions else ""),
            "claims": claims, "limitations": list(draft.limitations), "confidence": "low"}
