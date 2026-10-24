from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_article_search_llm import DeepSeekV4FlashLLM  # noqa: E402


class DeepSeekV4FlashLLMTests(unittest.TestCase):
    def test_default_and_explicit_timeouts_reach_both_clients(self) -> None:
        for kwargs, expected in [({}, None), ({"timeout": None}, None), ({"timeout": 0}, 0), ({"timeout": 0.25}, 0.25)]:
            with (
                self.subTest(kwargs=kwargs),
                patch.dict(os.environ, {"DEEPSEEK_EXTRACT_TIMEOUT": "300"}),
                patch("services.ai_article_search_llm.httpx.Client") as http_client,
                patch("services.ai_article_search_llm.OpenAI") as openai,
            ):
                llm = DeepSeekV4FlashLLM(api_key="test-key", **kwargs)

                self.assertEqual(expected, llm.timeout)
                http_client.assert_called_once_with(trust_env=False, timeout=expected)
                self.assertEqual(expected, openai.call_args.kwargs["timeout"])
                self.assertEqual(3, openai.call_args.kwargs["max_retries"])

    def test_disables_environment_proxy_loading_for_httpx_client(self) -> None:
        fake_http_client = object()
        fake_openai = MagicMock()

        with (
            patch("services.ai_article_search_llm.httpx.Client", return_value=fake_http_client) as mock_httpx_client,
            patch("services.ai_article_search_llm.OpenAI", return_value=fake_openai) as mock_openai,
        ):
            llm = DeepSeekV4FlashLLM(
                api_key="test-key",
                base_url="https://api.deepseek.com/v1",
                model="test-model",
                timeout=17,
            )

        mock_httpx_client.assert_called_once_with(trust_env=False, timeout=17)
        mock_openai.assert_called_once_with(
            api_key="test-key",
            base_url="https://api.deepseek.com/v1",
            timeout=17,
            http_client=fake_http_client,
            max_retries=3,
        )
        self.assertIs(llm.http_client, fake_http_client)
        self.assertIs(llm.client, fake_openai)
        self.assertEqual("test-model", llm.model)

    def test_chat_json_extracts_json_from_wrapped_text(self) -> None:
        llm = DeepSeekV4FlashLLM.__new__(DeepSeekV4FlashLLM)
        llm.chat = MagicMock(return_value='Here is the JSON:\n{"records": []}\nDone')

        self.assertEqual({"records": []}, llm.chat_json([{"role": "user", "content": "x"}]))

    def test_chat_json_retries_once_after_invalid_json(self) -> None:
        llm = DeepSeekV4FlashLLM.__new__(DeepSeekV4FlashLLM)
        llm.chat = MagicMock(side_effect=["not json", '{"records": [{"target_gene": "AK"}]}'])

        result = llm.chat_json([{"role": "user", "content": "x"}])

        self.assertEqual({"records": [{"target_gene": "AK"}]}, result)
        self.assertEqual(2, llm.chat.call_count)


if __name__ == "__main__":
    unittest.main()
