from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services import assistant_help, deepseek_http_client


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class DeepSeekHttpClientTests(unittest.TestCase):
    def test_forwards_unlimited_and_explicit_timeouts(self):
        for timeout in (None, 0, 0.25, 17):
            with self.subTest(timeout=timeout), patch.object(deepseek_http_client, "_get_session") as get_session:
                response = deepseek_http_client.post_chat_completions(
                    "https://api.deepseek.test/v1/", "key", {"messages": []}, timeout=timeout,
                )
                get_session.return_value.post.assert_called_once_with(
                    "https://api.deepseek.test/v1/chat/completions",
                    headers={"Authorization": "Bearer key", "Content-Type": "application/json"},
                    json={"messages": []},
                    timeout=timeout,
                )
                self.assertIs(response, get_session.return_value.post.return_value)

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

    def test_assistant_help_answer_llm_uses_pooled_client(self):
        response_payload = {"choices": [{"message": {"content": "answer"}}]}
        with patch.object(assistant_help, "api_config", return_value=("key", "https://api.deepseek.test/v1", "model")), patch.object(
            assistant_help,
            "post_chat_completions",
            return_value=FakeResponse(response_payload),
        ) as post:
            result = assistant_help.call_answer_llm("question", {"context": "value"})

        self.assertEqual("answer", result)
        post.assert_called_once()
        base_url, api_key, payload = post.call_args.kwargs["base_url"], post.call_args.kwargs["api_key"], post.call_args.kwargs["payload"]
        self.assertEqual("https://api.deepseek.test/v1", base_url)
        self.assertEqual("key", api_key)
        self.assertEqual("model", payload["model"])
        self.assertEqual(assistant_help.LLM_REQUEST_TIMEOUT_SECONDS, post.call_args.kwargs["timeout"])

if __name__ == "__main__":
    unittest.main()
