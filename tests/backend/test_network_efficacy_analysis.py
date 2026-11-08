import copy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services.workbench.efficacy_analysis import build_efficacy_analysis, metrics, prioritize_suggestions
from services.workbench.match_network import build_combined_network
from services.ai_assistant.llm_gateway import LlmGateway
from services.workbench.service import WorkbenchService


def values(**changes):
    return {'Target Pest': 'Species A', 'Target Gene': 'Gene A', 'Pest Developmental Stage': 'Larva',
            'Application Method': 'spray', 'Dosage': '10 ug/ml', 'Observation Time': '48 h',
            'Exposure Duration': '24 h', 'Experimental Environment': 'laboratory', 'Control': 'dsGFP',
            'Delivery Material': 'naked dsRNA', 'Phenotypic Result': 'corrected mortality 60%', 'Reference': 'paper-source', **changes}


def source(identifier='s1', **changes):
    return {'evidence_unit_id': identifier, 'source_kind': 'reader',
            'subject_ref': {'object_type': 'evidence_variant', 'object_id': identifier},
            'content': {'data': {**values(**changes), 'display_label': f'论文 · {identifier}'}}}


def candidate(number=1, **changes):
    return {'id': f'sigs:{number}', 'label': f'数据库 · {number}', 'database_ref': {'table': 'sigs', 'row_id': str(number)},
            'values': values(**{'Reference': f'paper-{number}', **changes})}


def analyze(sources, peers):
    return build_efficacy_analysis(sources, peers, build_combined_network(sources, peers))


def test_combined_graph_shares_database_nodes_and_keeps_unmatched_paper_records():
    sources = [source('s1'), source('s2'), source('s3', **{'Target Pest': 'other', 'Target Gene': '', 'Application Method': ''})]
    network = build_combined_network(sources, [candidate()])
    assert len(network['nodes']) == 4
    assert len(network['edges']) == 2
    assert network['total_sources'] == 3
    assert network['total_candidates'] == 1


def test_service_uses_every_frozen_paper_record_even_when_report_only_cites_one():
    import json
    records = [{'entry_id': 'entry', 'evidence_variant_id': f'v{i}', 'record': values(), 'rna_sequence': ''} for i in range(3)]
    snapshot = {'materials': [{'id': 'material1', 'kind': 'paper', 'title': '论文', 'source': {'submission_id': 1},
                              'normalized': {'reader_entities': {'rows': records}}}]}
    saved = {}
    class Repository:
        def get_report(self, *_):
            return {'status': 'completed', 'input_snapshot': snapshot, 'report': {'report': {'evidence_index': {}}}}
        def network_analysis(self, owner, wid, rid, digest, result=None):
            if result is not None: saved[digest] = result
            return saved.get(digest)
    service = WorkbenchService(repository=Repository(), reader_lookup=lambda *_: {'result_json': json.dumps({
        'document': {'title': '原文标题'}, 'display_records': [{'evidence_variant_id': f'v{i}'} for i in range(3)]})},
        match_candidate_loader=lambda: [candidate()], analysis_gateway=lambda *_: {'selected_ids': []})
    graph = service.get_match_network('owner', 'w', 'r')
    assert graph['total_sources'] == 3
    assert [n['label'] for n in graph['nodes'] if n['kind'] == 'paper'] == ['原文标题 · 001', '原文标题 · 002', '原文标题 · 003']
    assert len(graph['edges']) == 3
    result = service.analyze_network('owner', 'w', 'r', graph['content_hash'])
    assert result['model_status'] == 'completed' and result['suggestions'] == []
    assert service.get_match_network('owner', 'w', 'r')['analysis'] == result
    from services.workbench.materials import WorkbenchError
    with pytest.raises(WorkbenchError) as error:
        service.analyze_network('owner', 'w', 'r', 'changed')
    assert error.value.code == 'NETWORK_CHANGED'


def test_no_twelve_record_display_cap_and_no_scoring_of_enums():
    network = build_combined_network([source()], [candidate(n) for n in range(20)])
    assert len(network['edges']) == 20
    found = metrics({'Knockdown Efficiency': 'High', 'Phenotypic Result': '80% mortality at 50% concentration'})
    assert len(found) == 1 and found[0]['value'] == 80
    assert metrics({'Phenotypic Result': '80% mortality at day 3, 50% mortality at day 2'}) == []
    found = metrics({'Phenotypic Result': '98.6% decrease in expression; 85.6% nymph mortality'})
    assert len(found) == 1 and found[0]['value'] == 85.6
    assert metrics({'Phenotypic Result': 'no mortality at 10% concentration'}) == []


def test_ranking_uses_independent_comparable_studies_with_unit_normalization():
    peers = [candidate(i, **{'Phenotypic Result': f'corrected mortality {v}%', 'Observation Time': '2 d', 'Dosage': '0.01 mg/ml'})
             for i, v in enumerate([70, 60, 30], 1)]
    analysis = analyze([source()], peers)
    position = analysis['positions'][0]
    assert position['rank'] == 2 and position['ties'] == 1
    assert position['independent_studies'] == 3
    assert len(analysis['strengths']) == 1 and len(analysis['weaknesses']) == 1


@pytest.mark.parametrize('changed', [{'Observation Time': ''}, {'Exposure Duration': ''}, {'Control': ''},
    {'Observation Time': '72 h'}, {'Pest Developmental Stage': 'Adult'}, {'Reference': ''},
    {'Phenotypic Result': 'mortality 90%'}])
def test_missing_or_different_conditions_and_unknown_correction_prevent_ranking(changed):
    result = analyze([source()], [candidate(i, **changed) for i in range(4)])
    assert result['positions'][0]['rank'] is None
    assert not any(c['comparable'] for c in result['comparisons'])


def test_own_study_and_repeated_treatments_are_not_independent_references():
    peers = [candidate(1, Reference='paper-source'), candidate(2, Reference='same-study'),
             candidate(3, Reference='same-study', **{'Phenotypic Result': 'corrected mortality 80%'})]
    result = analyze([source()], peers)
    assert result['positions'][0]['independent_studies'] == 0
    assert result['positions'][0]['ambiguous_studies'] == 1
    assert result['positions'][0]['excluded_self'] == 1


def test_doi_variants_exclude_own_paper_and_a_missing_source_reference_is_flagged_not_blocked():
    result = analyze([source(Reference='https://doi.org/10.1234/EXAMPLE')], [candidate(Reference='doi:10.1234/example')])
    assert result['positions'][0]['excluded_self'] == 1
    assert not result['comparisons']
    result = analyze([source(Reference='')], [candidate(**{'Phenotypic Result': 'corrected mortality 80%', 'Delivery Material': 'carrier'})])
    options = result['suggestion_options']
    assert len(options) == 1
    assert any('database copies of this study cannot be excluded' in reason for reason in options[0]['limitations'])
    assert options[0]['reference'] == 'paper-1'


def test_match_grading_lets_gene_and_pest_matches_advise_but_keeps_weak_matches_silent():
    # Same gene, different pest: medium, still advises.
    gene_only = analyze([source()], [candidate(**{'Target Pest': 'Species B',
                                                  'Phenotypic Result': 'corrected mortality 80%'})])
    assert gene_only['suggestion_options']
    assert gene_only['suggestion_options'][0]['match_strength'] == 'medium'
    assert gene_only['per_source'][0]['matches']['medium'] == 1
    # Delivery method only: visible in the comparison, never advice.
    weak = analyze([source()], [candidate(**{'Target Pest': 'Species B', 'Target Gene': 'Gene B',
                                             'Phenotypic Result': 'corrected mortality 80%'})])
    assert weak['comparisons']
    assert not weak['suggestion_options']
    assert weak['per_source'][0]['matches']['weak'] == 1
    assert weak['per_source'][0]['strongest'] is None


def test_survival_and_knockdown_are_formal_endpoints_with_their_own_direction():
    found = metrics({'Phenotypic Result': 'survival rate of treated larvae 35% versus 80% in the dsGFP control'})
    assert found[0]['endpoint'] == 'Survival rate' and found[0]['value'] == 35 and found[0]['direction'] == 'lower'
    found = metrics({'Relative mRNA Level': 'knockdown efficiency of the target gene 72.5%'})
    assert found[0]['endpoint'] == 'Knockdown efficiency' and found[0]['direction'] == 'higher'
    assert metrics({'Knockdown Efficiency': 'High'}) == []


def test_each_record_gets_at_most_two_suggestions():
    sources = [source('s1'), source('s2')]
    peers = [candidate(n, **{'Phenotypic Result': f'corrected mortality {60 + n}%', 'Target Pest': 'Species A'})
             for n in range(1, 5)]
    result = analyze(sources, peers)
    counts = {}
    for item in result['suggestions']:
        counts[item['source_id']] = counts.get(item['source_id'], 0) + 1
    assert counts and all(count <= 2 for count in counts.values())
    three_for_one = [item['id'] for item in result['suggestion_options'] if item['source_id'] == 's1'][:3]
    assert len(three_for_one) == 3
    with pytest.raises(ValueError):
        prioritize_suggestions(result, lambda *_: {'selected_ids': three_for_one})


def test_model_can_only_select_source_linked_suggestions_and_does_not_change_numbers():
    result = analyze([source()], [candidate(1, **{'Phenotypic Result': 'corrected mortality 80%', 'Delivery Material': 'carrier'})])
    before = copy.deepcopy(result['comparisons'])
    calls = []
    def gateway(purpose, messages):
        calls.append(purpose)
        return {'selected_ids': ['option:1'], 'invented_text': '100% effective'}
    selected = prioritize_suggestions(result, gateway)
    assert selected['comparisons'] == before
    assert selected['suggestions'][0]['comparison_id'] in {c['id'] for c in before}
    assert '100%' not in str(selected['suggestions'])
    assert calls == ['network_analysis']
    with pytest.raises(ValueError):
        prioritize_suggestions(result, lambda *_: {'selected_ids': ['invented']})


def test_thinking_is_explicitly_disabled_for_network_analysis_in_every_retry(monkeypatch):
    class Response:
        def __init__(self, status): self.status_code = status
        def raise_for_status(self): pass
        def json(self): return {'choices': [{'finish_reason': 'stop', 'message': {'content': '{"selected_ids":[]}'}}]}
    sent = []
    def post(base, key, payload, timeout):
        sent.append(copy.deepcopy(payload))
        return Response(503 if len(sent) == 1 else 200)
    with patch('services.ai_assistant.llm_gateway.get_llm_runtime_settings', return_value={'api_key': 'test', 'base_url': 'https://test', 'model': 'deepseek-v4-flash'}), \
         patch('services.ai_assistant.llm_gateway.post_chat_completions', side_effect=post), \
         patch('services.ai_assistant.llm_gateway.time.sleep'):
        monkeypatch.setenv('V16_NETWORK_ANALYSIS_THINKING', 'enabled')
        LlmGateway(retries=1)('network_analysis', [{'role': 'user', 'content': 'test'}])
    assert len(sent) == 2
    assert all(p['thinking'] == {'type': 'disabled'} for p in sent)
