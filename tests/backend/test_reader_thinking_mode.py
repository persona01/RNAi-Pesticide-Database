"""Reader SDK requests explicitly select non-thinking without changing facts."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from services.ai_article_search_llm import DeepSeekV4FlashLLM


@pytest.mark.parametrize('model,configured,expected', [
    ('deepseek-v4-flash', None, 'disabled'),
    ('deepseek-flash', None, 'disabled'),
    ('deepseek-v4-flash', 'enabled', 'enabled'),
    ('other-model', None, None),
])
def test_reader_sdk_thinking_parameter_and_metrics(model, configured, expected):
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
        message=SimpleNamespace(content='{"records":[{"dosage":"10 ng"}]}'))], usage=None)
    create = AsyncMock(return_value=response)
    sdk = MagicMock()
    sdk.__aenter__ = AsyncMock(return_value=sdk)
    sdk.__aexit__ = AsyncMock(return_value=False)
    sdk.chat.completions.create = create
    metrics = []
    with patch.dict(os.environ), patch('services.ai_article_search_llm.AsyncOpenAI', return_value=sdk) as factory:
        os.environ.pop('AI_READER_THINKING', None)
        if configured:
            os.environ['AI_READER_THINKING'] = configured
        llm = DeepSeekV4FlashLLM(api_key='fixture-key', model=model)
        assert llm.chat_json([{'role': 'user', 'content': 'fixture'}], metric_callback=metrics.append) == {
            'records': [{'dosage': '10 ng'}]}
    kwargs = create.call_args.kwargs
    if expected is None:
        assert 'extra_body' not in kwargs
    else:
        assert kwargs['extra_body'] == {'thinking': {'type': expected}}
    assert factory.call_args.kwargs['max_retries'] == 0
    assert create.await_count == 1
    assert metrics[0]['thinking_mode'] == (expected or 'provider_default')


def test_invalid_thinking_setting_is_rejected_before_any_request():
    with patch.dict(os.environ, {'AI_READER_THINKING': 'typo'}):
        with pytest.raises(ValueError, match='AI_READER_THINKING'):
            DeepSeekV4FlashLLM(api_key='fixture-key')
