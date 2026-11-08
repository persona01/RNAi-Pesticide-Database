"""Saved-report handoff contracts; no model or database calls."""
from pathlib import Path
from copy import deepcopy
import json
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from services.workbench.materials import WorkbenchError
from services.workbench.report_reference import followup_question, resolve_report_reference


def completed_report():
    return {
        "status": "completed",
        "report": {
            "report_id": "report-1", "workspace_id": "workspace-1", "status": "supported",
            "input_scope": {"question": "Compare RNAi delivery methods"},
            "overview": {"scope_summary": "Paper and sequence", "conclusions": []},
            "positive_references": [],
            "findings": [{"id": "finding-1", "statement": "A reported treatment reduced survival.",
                          "claim_type": "reported_result", "evidence_unit_ids": ["unit-1"]}],
            "implications": [], "methods_and_limits": {},
            "evidence_index": {"unit-1": {
                "evidence_unit_id": "unit-1", "evidence_id": "evidence-1", "evidence_ids": ["evidence-1"],
                "fact_atom_ids": ["atom-1"], "task_id": "task-1", "source_kind": "reader",
                "tool": "material_evidence_query", "content": {"result": "Reported reduced survival"},
                "source_locators": [{"page": 2}],
            }},
            "network": {"nodes": [], "edges": []},
        },
    }


def test_completed_report_is_resolved_by_server_and_keeps_evidence_provenance():
    calls = []
    service = SimpleNamespace(get_report=lambda *args: (calls.append(args), completed_report())[1])
    ref = resolve_report_reference(service, "owner", "workspace-1", "report-1",
                                   finding_ids=["finding-1"])
    assert calls == [("owner", "workspace-1", "report-1")]
    assert ref["findings"][0]["evidence_unit_ids"] == ["unit-1"]
    assert ref["evidence"][0]["source_locators"] == [{"page": 2}]


@pytest.mark.parametrize("kwargs, code", [
    ({"finding_ids": ["invented"]}, "UNKNOWN_SOURCE_FINDING"),
    ({"evidence_unit_ids": ["invented"]}, "UNKNOWN_SOURCE_EVIDENCE"),
])
def test_client_cannot_invent_report_references(kwargs, code):
    service = SimpleNamespace(get_report=lambda *_: completed_report())
    with pytest.raises(WorkbenchError) as exc:
        resolve_report_reference(service, "owner", "workspace-1", "report-1", **kwargs)
    assert exc.value.code == code


def test_followup_includes_report_and_recent_answer_without_treating_answer_as_source():
    reference = {"report_id": "report-1", "findings": [{"id": "finding-1"}]}
    question = followup_question([
        {"role": "user", "content": "What did the report show?"},
        {"role": "assistant", "content": "It reported reduced survival."},
        {"role": "user", "content": "Compare this with the sequence result."},
    ], reference)
    assert "finding-1" in question
    assert "It reported reduced survival." in question
    assert "Compare this with the sequence result." in question
    assert "not original experimental records" in question


def test_paper_analysis_excerpt_reads_model_fields_not_removed_names():
    stored = completed_report()
    stored['report']['paper_analysis'] = {
        'summary': 'Injected dsRNA reduced nymph survival.',
        'methods': [{'aspect': aspect, 'description': 'Reported method.', 'evaluation': 'Adequate.'}
                    for aspect in ('biological_effect', 'dose_and_time', 'statistics', 'use_conditions')],
        'conclusion': 'Knockdown reduced survival.',
        'gaps': 'No field trial was reported.',
    }
    service = SimpleNamespace(get_report=lambda *_: stored)
    ref = resolve_report_reference(service, 'owner', 'workspace-1', 'report-1')
    paper = ref['paper_analysis']
    assert paper['conclusion'] == 'Knockdown reduced survival.'
    assert paper['gaps'] == 'No field trial was reported.'
    assert len(paper['methods']) == 4
    assert 'assessment' not in paper


def test_large_default_report_excerpt_fits_budget_without_mutating_saved_report():
    stored = completed_report()
    report = stored['report']
    report['findings'] = [dict(report['findings'][0], id=f'f{i}',
                               statement='x' * 1100, limitations=['restriction ' * 70] * 8)
                          for i in range(12)]
    original = deepcopy(stored)
    service = SimpleNamespace(get_report=lambda *_: stored)
    ref = resolve_report_reference(service, 'owner', 'workspace-1', 'report-1')
    assert len(json.dumps(ref, ensure_ascii=False, separators=(',', ':'))) <= 28000
    assert ref['truncated'] is True
    assert ref['findings'] and ref['evidence']
    assert ref['context_role'] == 'prior_interpretation_not_new_evidence'
    assert stored == original
    assert 'Question:' in followup_question([{'role': 'user', 'content': 'Explain the report'}], ref)


def test_explicit_large_selection_is_not_silently_dropped():
    stored = completed_report()
    stored['report']['findings'] = [dict(stored['report']['findings'][0], id=f'f{i}',
                                       statement='x' * 1100, limitations=['restriction ' * 70] * 8)
                                  for i in range(12)]
    service = SimpleNamespace(get_report=lambda *_: stored)
    with pytest.raises(WorkbenchError) as exc:
        resolve_report_reference(service, 'owner', 'workspace-1', 'report-1',
                                 finding_ids=[f'f{i}' for i in range(12)])
    assert exc.value.code == 'SOURCE_CONTEXT_TOO_LARGE'
