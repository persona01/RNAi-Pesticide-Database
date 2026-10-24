"""Report interpretation and live database retrieval keep distinct inputs."""
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services import ai_service, assistant_help
from services.ai_assistant.contracts import SessionState


def test_direct_question_explicitly_disables_thinking(monkeypatch):
    monkeypatch.setattr(assistant_help, 'api_config', lambda: ('test', 'https://test.invalid', 'deepseek-v4-flash'))
    response = MagicMock()
    response.json.return_value = {'choices': [{'message': {'content': 'answer'}}]}
    post = MagicMock(return_value=response)
    monkeypatch.setattr(assistant_help, 'post_chat_completions', post)
    assert assistant_help.call_answer_llm('question', {}) == 'answer'
    assert post.call_args.kwargs['payload']['thinking'] == {'type': 'disabled'}


@pytest.mark.parametrize('question', [
    '这份报告研究了哪些害虫和靶基因？请根据报告概括。',
    '报告中的关联结果是否足以证明药效？还缺少哪些验证？',
    '根据报告，如果只能补做一项实验，你建议优先做什么？',
])
def test_report_question_uses_authorized_excerpt_without_new_database_calls(monkeypatch, question):
    called = []
    monkeypatch.setattr(ai_service, 'call_answer_llm', lambda query, context: (called.append(query), 'based on saved report')[1])
    monkeypatch.setattr(ai_service, '_new_assistant_workflow', lambda: pytest.fail('Unrequested database query'))
    result = list(ai_service.run_ai_pipeline([{'role': 'user', 'content': 'server checked report excerpt'}],
        'fixture', request_id='test', _assistant_locked_state=SessionState(), capability_query=question))
    assert called == ['server checked report excerpt']
    assert result[-1]['data'].metadata['source_policy'] == 'report_context'


def test_explicit_new_database_query_still_enters_evidence_workflow(monkeypatch):
    entered = []
    def workflow():
        entered.append(True)
        raise RuntimeError('fixture stops before model call')
    monkeypatch.setattr(ai_service, '_new_assistant_workflow', workflow)
    monkeypatch.setattr(ai_service, 'call_answer_llm', lambda *_: pytest.fail('Database request bypassed review'))
    list(ai_service.run_ai_pipeline([{'role': 'user', 'content': 'server checked report excerpt'}],
        'fixture', request_id='test', _assistant_locked_state=SessionState(),
        capability_query='检索公共数据库中相关实验案例'))
    assert entered
