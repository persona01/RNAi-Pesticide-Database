import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from services.ai_assistant.composer import Composer
from services.workbench.contracts import ReportDraft
from services.workbench.paper_analysis import METHOD_ASPECTS
from services.workbench.experiment_analysis import ExperimentAnalysisDraft
from services.workbench.report import build_report_artifact

EXPERIMENT = {
    'target_gene': 'CYP6AE14', 'target_pest': 'Helicoverpa armigera', 'rna_type': 'dsRNA',
    'delivery': 'artificial diet feeding',
    'efficacy': {'endpoint': 'Mortality', 'value': 78.5, 'unit': '%'},
}
EXPERIMENT_ANALYSIS = {
    'summary': 'CYP6AE14 dsRNA was fed to Helicoverpa armigera; the record reports 78.5% mortality.',
    'conclusion': 'The submitted record reports 78.5% mortality for this target.',
    'gaps': 'No control group or replicate count is stated, so the reported value cannot be attributed to the treatment.',
}


def fixture():
    spec = importlib.util.spec_from_file_location('paper_fixture', ROOT / 'tests/fixtures/workbench_report/build_fixture.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_fixture()


def experiment_snapshot(snapshot):
    """A workspace whose only material is the submitted experiment."""
    materials = [{
        'id': 'experiment-1', 'kind': 'experiment', 'title': 'CYP6AE14 · Helicoverpa armigera',
        'source': EXPERIMENT, 'content_hash': 'fixture-experiment-hash',
        'normalized': {'record': {'target_gene': 'CYP6AE14', 'Mortality': '78.5%'},
                       'provided_fields': ['target_gene', 'efficacy'], 'unit_conversion': False},
    }]
    # The fixture's local requests point at the paper and text materials.
    return snapshot.model_copy(update={'materials': tuple(
        type(snapshot.materials[0]).model_validate(material) for material in materials), 'requests': ()})


def snapshot_with_experiment_material(snapshot):
    """Keeps the fixture evidence resolvable while the draft reports an experiment."""
    experiment = type(snapshot.materials[0]).model_validate({
        'id': 'experiment-1', 'kind': 'experiment', 'title': 'CYP6AE14 · Helicoverpa armigera',
        'source': EXPERIMENT, 'content_hash': 'fixture-experiment-hash',
        'normalized': {'record': {'target_gene': 'CYP6AE14', 'Mortality': '78.5%'},
                       'provided_fields': ['target_gene', 'efficacy'], 'unit_conversion': False},
    })
    return snapshot.model_copy(update={'materials': (*snapshot.materials, experiment)})


def paper_draft():
    return {'summary': 'The paper tests biological effects of target-specific dsRNA.',
            'methods': [{'aspect': aspect, 'description': 'The extracted information is incomplete.',
                         'evaluation': 'The extracted information is insufficient for an assessment.'}
                        for aspect in METHOD_ASPECTS],
            'conclusion': 'Results support treatment effects under the tested conditions.',
            'gaps': 'Only one dose was tested, so dose dependence is not established.'}


def experiment_result(result):
    draft = ReportDraft(overview={'scope_summary': 'Submitted experiment record.'},
                        experiment_analysis=EXPERIMENT_ANALYSIS)
    return result.model_copy(update={'answer': result.answer.model_copy(update={'report': draft})})


def test_an_experiment_report_has_one_section_with_conclusion_and_gaps():
    snapshot, result = fixture()
    snapshot = snapshot_with_experiment_material(snapshot)
    artifact = build_report_artifact(snapshot, experiment_result(result))
    assert [section['id'] for section in artifact['sections']] == ['experiment_overview']
    section = artifact['sections'][0]
    assert section['title'] == 'Experiment overview and assessment'
    assert section['conclusion'] == EXPERIMENT_ANALYSIS['conclusion']
    assert section['gaps'] == EXPERIMENT_ANALYSIS['gaps']
    assert artifact['report'].get('paper_analysis') is None
    assert '# RNA Pesticide Experiment Analysis' in artifact['markdown']
    assert '### Not established' in artifact['markdown']
    assert 'Next research directions' not in artifact['markdown']


def test_a_paper_workspace_still_gets_the_paper_sections():
    snapshot, result = fixture()
    draft = ReportDraft(overview={'scope_summary': paper_draft()['summary']}, paper_analysis=paper_draft())
    result = result.model_copy(update={'answer': result.answer.model_copy(update={'report': draft})})
    artifact = build_report_artifact(snapshot, result)
    assert [section['id'] for section in artifact['sections']] == ['paper_overview', 'paper_methods']


def test_the_composer_asks_for_the_shape_the_workspace_needs():
    snapshot, result = fixture()
    snapshot = experiment_snapshot(snapshot)
    captured = []

    def llm(purpose, messages):
        captured.extend(messages)
        return {'report': {'experiment_analysis': EXPERIMENT_ANALYSIS}}

    output, _ = Composer(llm).run({'report_mode': True, 'input_snapshot': snapshot.model_dump(mode='json'),
                                   'answer_packet': result.answer_packet.model_dump(mode='json')})
    assert output.report.experiment_analysis.conclusion == EXPERIMENT_ANALYSIS['conclusion']
    instruction = captured[0]['content']
    assert 'experiment_analysis' in instruction and 'paper_analysis' not in instruction
    assert 'own submitted experiment' in instruction
    assert 'do not propose experiments' in instruction
    payload = json.loads(captured[1]['content'])
    assert 'experiment_records' in payload and 'paper_records' not in payload


def test_the_composer_rejects_a_paper_report_for_an_experiment_workspace():
    snapshot, result = fixture()
    snapshot = experiment_snapshot(snapshot)

    def llm(purpose, messages):
        return {'report': {'paper_analysis': {'summary': 'x', 'methods': [], 'conclusion': 'y', 'gaps': 'z'}}}

    with pytest.raises(ValueError):
        Composer(llm).run({'report_mode': True, 'input_snapshot': snapshot.model_dump(mode='json'),
                           'answer_packet': result.answer_packet.model_dump(mode='json')})


def test_experiment_analysis_requires_conclusion_and_gaps_and_has_no_directions():
    assert set(ExperimentAnalysisDraft.model_fields) == {'summary', 'conclusion', 'gaps'}
    ExperimentAnalysisDraft.model_validate(EXPERIMENT_ANALYSIS)
    for missing in ('conclusion', 'gaps'):
        value = {key: item for key, item in EXPERIMENT_ANALYSIS.items() if key != missing}
        with pytest.raises(ValueError):
            ExperimentAnalysisDraft.model_validate(value)


def test_experiment_report_has_no_charts_section():
    snapshot, result = fixture()
    snapshot = snapshot_with_experiment_material(snapshot)
    artifact = build_report_artifact(snapshot, experiment_result(result))
    assert 'charts' not in json.dumps(artifact['sections'], ensure_ascii=False)


def test_paper_overview_title_drops_the_chart_promise_without_charts():
    snapshot, result = fixture()
    draft = ReportDraft(overview={'scope_summary': paper_draft()['summary']}, paper_analysis=paper_draft())
    result = result.model_copy(update={'answer': result.answer.model_copy(update={'report': draft})})
    artifact = build_report_artifact(snapshot, result)
    assert artifact['sections'][0]['charts'] == []
    assert artifact['sections'][0]['title'] == 'Paper overview'
