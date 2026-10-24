"""Publication boundaries using local fixtures, never model requests or a database."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services.ai_article_search_processor import AIArticleSearchProcessor, TaskCancelledError


def processor_with(outcomes):
    processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
    processor.eligibility_mode = 'frozen'
    processor.llm = SimpleNamespace(model='local-fixture-only')
    processor.parser = SimpleNamespace(parse_pdf=lambda *a, **kw: [{'page_num': 1, 'content': 'fixture'}])
    def extract(categories, text, **kwargs):
        outcome = outcomes[int(text)]
        if isinstance(outcome, Exception):
            raise outcome
        return {'status': 'done', 'records': [{'category': 'sigs', 'target_pest': 'Spodoptera frugiperda',
            'target_gene': outcome, 'rna_type': 'dsRNA',
            'owner_binding': {'target_genes': [outcome], 'measured_genes': [outcome]}}],
            'cpr': {'_document_only': True}, 'diagnostic': {'candidate_count': 1}, 'raw_response': ''}
    processor.extract_window = extract
    return processor


def run(outcomes):
    windows = [{'text': str(index)} for index in range(len(outcomes))]
    with patch('services.ai_article_search_processor.build_budgeted_windows', return_value=windows):
        return processor_with(outcomes).run_pdf('fixture.pdf', document_sha256='a' * 64)


def test_successful_windows_are_published_without_failure_marker():
    output = run([RuntimeError('response disconnected'), 'CHS1', 'V-ATPase'])
    assert output.public_result['summary']['projection_count'] == 2
    assert {row['record']['Target Gene'] for row in output.public_result['display_records']} == {'CHS1', 'V-ATPase'}
    assert 'failed_windows' not in output.public_result
    assert len(output.internal_result['diagnostics']['extraction']['failed_windows']) == 1


def test_all_failed_windows_still_fail():
    with pytest.raises(RuntimeError, match='response disconnected'):
        run([RuntimeError('response disconnected')])


def test_user_cancellation_prevents_publication_even_with_successful_window():
    with pytest.raises(TaskCancelledError):
        run(['CHS1', TaskCancelledError('cancelled')])
