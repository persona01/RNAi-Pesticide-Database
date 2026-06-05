from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services import answer_summarizer, ai_service, deepseek_http_client
from services.multi_task_decomposer import MultiTaskDecomposer


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class DeepSeekHttpClientTests(unittest.TestCase):
    def tearDown(self):
        if hasattr(deepseek_http_client._thread_local, "session"):
            delattr(deepseek_http_client._thread_local, "session")

    def test_reuses_session_within_thread(self):
        if hasattr(deepseek_http_client._thread_local, "session"):
            delattr(deepseek_http_client._thread_local, "session")

        first = deepseek_http_client._get_session()
        second = deepseek_http_client._get_session()

        self.assertIs(first, second)

    def test_uses_distinct_sessions_across_threads(self):
        sessions = []

        def collect_session():
            if hasattr(deepseek_http_client._thread_local, "session"):
                delattr(deepseek_http_client._thread_local, "session")
            sessions.append(deepseek_http_client._get_session())

        threads = [threading.Thread(target=collect_session) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(2, len(sessions))
        self.assertIsNot(sessions[0], sessions[1])

    def test_ai_service_answer_llm_uses_pooled_client(self):
        response_payload = {"choices": [{"message": {"content": "answer"}}]}
        with patch.object(ai_service, "_api_config", return_value=("key", "https://api.deepseek.test/v1", "model")), patch.object(
            ai_service,
            "post_chat_completions",
            return_value=FakeResponse(response_payload),
        ) as post:
            result = ai_service._call_answer_llm("question", {"context": "value"})

        self.assertEqual("answer", result)
        post.assert_called_once()
        base_url, api_key, payload = post.call_args.kwargs["base_url"], post.call_args.kwargs["api_key"], post.call_args.kwargs["payload"]
        self.assertEqual("https://api.deepseek.test/v1", base_url)
        self.assertEqual("key", api_key)
        self.assertEqual("model", payload["model"])
        self.assertEqual(ai_service._LLM_REQUEST_TIMEOUT_SECONDS, post.call_args.kwargs["timeout"])

    def test_answer_summarizer_uses_pooled_client(self):
        response_payload = {"choices": [{"message": {"content": "answer"}}]}
        with patch.object(answer_summarizer, "DEEPSEEK_API_KEY", "key"), patch.object(
            answer_summarizer, "DEEPSEEK_API_BASE", "https://api.deepseek.test/v1"
        ), patch.object(answer_summarizer, "DEEPSEEK_MODEL", "model"), patch.object(
            answer_summarizer,
            "post_chat_completions",
            return_value=FakeResponse(response_payload),
        ) as post:
            result = answer_summarizer._call_llm([{"role": "user", "content": "hi"}])

        self.assertEqual(response_payload, result)
        post.assert_called_once()
        self.assertEqual(60, post.call_args.kwargs["timeout"])

    def test_multi_task_decomposer_uses_pooled_client(self):
        response_payload = {"choices": [{"message": {"content": '{"questions": ["one", "two"]}'}}]}
        with patch("config.DEEPSEEK_API_KEY", "key"), patch(
            "config.DEEPSEEK_API_BASE", "https://api.deepseek.test/v1"
        ), patch("config.DEEPSEEK_MODEL", "model"), patch(
            "services.multi_task_decomposer.post_chat_completions",
            return_value=FakeResponse(response_payload),
        ) as post:
            result = MultiTaskDecomposer()._llm_decompose("one and two")

        self.assertEqual(["one", "two"], result)
        post.assert_called_once()
        self.assertEqual(60, post.call_args.kwargs["timeout"])


if __name__ == "__main__":
    unittest.main()
