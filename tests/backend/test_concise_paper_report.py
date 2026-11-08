import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from services.workbench.paper_analysis import PaperReportData, PaperAnalysisDraft, METHOD_ASPECTS, build_effect_charts
from services.workbench.contracts import ReportDraft
from services.workbench.report import build_report_artifact
from services.ai_assistant.composer import Composer
from services.ai_article_search_processor import AIArticleSearchProcessor


def draft():
    return {'summary': 'The paper tests biological effects of target-specific dsRNA under the reported experimental conditions.',
            'methods': [{'aspect': aspect, 'description': 'The extracted information does not include the complete method.',
                         'evaluation': 'The extracted information is insufficient for an assessment.'} for aspect in METHOD_ASPECTS],
            'conclusion': 'Results support treatment effects under the tested conditions.',
            'gaps': 'Only one dose and one insect stage were tested. Broader applicability is not established.'}


def observation(**kwargs):
    return dict(experiment='one experiment', treatment='dsRNA formulation', target_gene='CHS1',
                endpoint='Mortality', value=20, unit='%', dose=10, dose_unit='ng/insect',
                observation_time=24, observation_time_unit='h', control='dsGFP', **kwargs)


def batch(rows):
    return PaperReportData(observations=rows)


def fixture():
    spec = importlib.util.spec_from_file_location('paper_fixture', ROOT / 'tests/fixtures/workbench_report/build_fixture.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.load_fixture()


def test_chart_generation_preserves_numbers_and_does_not_invent_missing_axes():
    first = observation()
    second = {**first, 'observation_time': 48, 'value': 55}
    charts = build_effect_charts([batch([first, second])])
    assert [c.kind for c in charts] == ['time_effect']
    assert [(p.x, p.y) for p in charts[0].points] == [(24, 20), (48, 55)]
    assert 'Dose: 10 ng/insect' in charts[0].conditions
    assert build_effect_charts([]) == ()


@pytest.mark.parametrize('changed', [{'dose': 20}, {'observation_time_unit': 'd'},
                                    {'target_gene': 'other'}, {'conditions': 'different temperature'}])
def test_incompatible_conditions_do_not_form_a_time_curve(changed):
    first = observation()
    second = {**first, 'observation_time': 48, 'value': 55, **changed}
    assert not any(c.kind == 'time_effect' for c in build_effect_charts([batch([first, second])]))


def test_dose_and_protection_intervals_are_different_axes():
    first = observation()
    dose = build_effect_charts([batch([first, {**first, 'dose': 50, 'value': 70}])])
    assert [c.kind for c in dose] == ['dose_effect']
    first.update(challenge_interval=1, challenge_interval_unit='d')
    protection = build_effect_charts([batch([first, {**first, 'challenge_interval': 7, 'value': 10}])])
    assert [c.kind for c in protection] == ['protection_interval']


def test_conflicting_same_x_values_and_separate_windows_are_not_merged():
    first = observation()
    assert build_effect_charts([batch([first, {**first, 'value': 99}, {**first, 'observation_time': 48}])]) == ()
    assert build_effect_charts([batch([first]), batch([{**first, 'observation_time': 48}])]) == ()


def test_four_review_aspects_are_required_and_ordered():
    value = draft()
    PaperAnalysisDraft.model_validate(value)
    value['methods'][0]['aspect'] = 'statistics'
    with pytest.raises(ValueError, match='four specified aspects'):
        PaperAnalysisDraft.model_validate(value)


def test_absent_units_do_not_discard_other_observations_or_become_invented_axes():
    first = observation()
    value = {**first, 'observation_time': None, 'observation_time_unit': None,
             'challenge_interval_unit': None}
    result = batch([first, value])
    assert result.observations[1].observation_time_unit == ''
    assert build_effect_charts([result]) == ()


def test_molecular_expression_is_not_plotted_as_biological_effect():
    first = {**observation(), 'endpoint': 'relative mRNA expression'}
    assert build_effect_charts([batch([first, {**first, 'observation_time': 48}])]) == ()


def test_composer_new_report_has_no_citation_output_or_public_database_input():
    snapshot, result = fixture()
    captured = []
    def llm(purpose, messages):
        captured.extend(messages)
        return {'report': {'paper_analysis': draft()}}
    output, _ = Composer(llm).run({'report_mode': True, 'input_snapshot': snapshot.model_dump(mode='json'),
                                 'answer_packet': result.answer_packet.model_dump(mode='json')})
    assert output.report.paper_analysis.summary == draft()['summary']
    payload = json.loads(captured[1]['content'])
    assert 'answer_packet' not in payload and 'accepted_evidence_unit_ids' not in payload
    assert 'paper_records' in payload and 'paper_report_data' in payload
    assert 'Charts are built by the server' in captured[0]['content']


def test_saved_report_has_two_sections_and_no_provenance_in_markdown():
    snapshot, result = fixture()
    value = ReportDraft(overview={'scope_summary': draft()['summary']}, paper_analysis=draft())
    result = result.model_copy(update={'answer': result.answer.model_copy(update={'report': value})})
    artifact = build_report_artifact(snapshot, result)
    assert [s['id'] for s in artifact['sections']] == ['paper_overview', 'paper_methods']
    assert artifact['markdown'].count('\n## ') == 2
    assert len(artifact['report']['paper_analysis']['methods']) == 4
    for forbidden in ('#evidence-', 'evidence_id', 'source_locators', '报告：', '阳性案例参照', '研究启示'):
        assert forbidden not in artifact['markdown']


def test_gaps_stay_inside_the_methods_section_and_never_become_advice():
    snapshot, result = fixture()
    value = draft()
    report = ReportDraft(overview={'scope_summary': draft()['summary']}, paper_analysis=value)
    result = result.model_copy(update={'answer': result.answer.model_copy(update={'report': report})})
    artifact = build_report_artifact(snapshot, result)
    assert [s['id'] for s in artifact['sections']] == ['paper_overview', 'paper_methods']
    methods_section = artifact['sections'][1]
    assert methods_section['conclusion'] == value['conclusion']
    assert methods_section['gaps'] == value['gaps']
    assert '### Supported conclusion' in artifact['markdown']
    assert '### Not established' in artifact['markdown']
    assert 'Next research directions' not in artifact['markdown']
    # The contract has no field for proposing experiments any more.
    assert set(PaperAnalysisDraft.model_fields) == {'summary', 'methods', 'conclusion', 'gaps'}


def test_a_paper_gaps_paragraph_is_required():
    for missing in ('conclusion', 'gaps'):
        value = draft()
        value.pop(missing)
        with pytest.raises(ValueError):
            PaperAnalysisDraft.model_validate(value)


def test_same_pass_reader_keeps_report_data_out_of_database_records():
    processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
    processor._run_llm_json = lambda *args, **kwargs: {'status': 'success', 'records': [
        {'category': 'sigs', 'target_pest': 'test insect', 'target_gene': 'CHS1', 'rna_type': 'dsRNA'}],
        'report_data': {'observations': [observation()], 'statistics': 'Three independent repeats.'}}
    payload = processor.extract_window(['sigs'], 'fixture text')
    assert payload['report_data']['observations'][0]['value'] == 20
    assert 'report_data' not in payload['records'][0]
    assert 'report_data' not in payload['diagnostic']['omitted_output_keys']
