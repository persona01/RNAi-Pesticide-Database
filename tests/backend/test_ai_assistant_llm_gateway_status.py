from __future__ import annotations

import os
import sys
import threading
import unittest
import requests
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_assistant.llm_gateway import LlmGatewayError, LlmGateway  # noqa: E402
from services.ai_assistant.resource_budget import ResourceCancelledError  # noqa: E402


class FakeResponse:
    status_code = 200

    def __init__(self, content='{"ok": true}', finish_reason="stop"):
        self.content = content
        self.finish_reason = finish_reason

    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{
            "finish_reason": self.finish_reason,
            "message": {"content": self.content, "reasoning_content": '{"private_reasoning": true}'},
        }]}


class LlmGatewayStatusTests(unittest.TestCase):
    def assert_response_error(self, response, expected_code):
        events = []
        gateway = LlmGateway(retries=2, emit_status=lambda *event: events.append(event))
        with (
            patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                "api_key": "secret-key", "base_url": "https://llm.test", "model": "model",
            }),
            patch("services.ai_assistant.llm_gateway.post_chat_completions", return_value=response) as post,
            patch("services.ai_assistant.llm_gateway.time.sleep") as sleep,
        ):
            with self.assertRaises(LlmGatewayError) as caught:
                gateway("composer", [{"role": "user", "content": "private prompt"}])
        error = caught.exception
        self.assertEqual(expected_code, error.code)
        self.assertEqual("composer", error.purpose)
        self.assertEqual(200, error.status_code)
        self.assertEqual(1, error.attempts)
        self.assertTrue(str(error))
        post.assert_called_once()
        sleep.assert_not_called()
        self.assertEqual(["llm_waiting", "llm_provider_call"], [event[0] for event in events])
        for private in ("secret-key", "private prompt", "private_reasoning", "private-body"):
            self.assertNotIn(private, str(error) + repr(events))
        self.assertEqual(1, len(gateway.metrics))
        self.assertEqual(len(response.content) if isinstance(response.content, str) else 0,
                         gateway.totals()["llm_output_chars"])

    def test_empty_body_does_not_fall_back_to_reasoning_or_retry(self):
        for content in (None, "", " \n\t"):
            with self.subTest(content=content):
                self.assert_response_error(FakeResponse(content), "V16_LLM_EMPTY_CONTENT")

    def test_truncation_is_rejected_even_if_body_is_parseable(self):
        for content in (None, "", '{"private-body":', '{"ok": true}'):
            with self.subTest(content=content):
                self.assert_response_error(FakeResponse(content, "length"), "V16_LLM_TRUNCATED")

    def test_invalid_json_is_not_misclassified_as_truncation(self):
        self.assert_response_error(FakeResponse('{"private-body":'), "V16_LLM_INVALID_JSON")

    def test_non_object_json_is_rejected(self):
        for content in ("null", "[]", "true", '"private-body"'):
            with self.subTest(content=content):
                self.assert_response_error(FakeResponse(content), "V16_LLM_INVALID_JSON")

    def test_provider_rejection_keeps_status_and_provider_message(self):
        response = FakeResponse()
        response.status_code = 400
        response.text = '{"error":{"message":"Prompt must contain the word json"}}'
        events = []
        gateway = LlmGateway(retries=2, emit_status=lambda *event: events.append(event))
        with (
            patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                "api_key": "secret-key", "base_url": "https://llm.test", "model": "model",
            }),
            patch("services.ai_assistant.llm_gateway.post_chat_completions", return_value=response) as post,
            patch("services.ai_assistant.llm_gateway.time.sleep") as sleep,
        ):
            with self.assertRaises(LlmGatewayError) as caught:
                gateway("composer", [{"role": "user", "content": "private prompt"}])
        error = caught.exception
        self.assertEqual("V16_LLM_PROVIDER_REJECTED", error.code)
        self.assertEqual(400, error.status_code)
        self.assertEqual(1, error.attempts)
        self.assertIn("400", str(error))
        self.assertIn("word json", str(error))
        self.assertNotIn("secret-key", str(error))
        self.assertNotIn("private prompt", str(error))
        post.assert_called_once()
        sleep.assert_not_called()
        self.assertEqual([], gateway.metrics)

    def test_omitted_timeout_preserves_v16_environment_default(self):
        with patch.dict(os.environ, {"V16_LLM_TIMEOUT_SECONDS": "47"}):
            gateway = LlmGateway()
        self.assertEqual(47, gateway.timeout_seconds)
        self.assertEqual(30.0, gateway.queue_timeout_seconds)

    def test_omitted_timeout_preserves_v16_builtin_default(self):
        with patch.dict(os.environ):
            os.environ.pop("V16_LLM_TIMEOUT_SECONDS", None)
            gateway = LlmGateway()
        self.assertEqual(90, gateway.timeout_seconds)
        self.assertEqual(30.0, gateway.queue_timeout_seconds)

    def test_explicit_timeout_and_queue_values_reach_transport_and_budget(self):
        cases = [
            ({"timeout_seconds": None}, None, None),
            ({"timeout_seconds": 0}, 0, 30.0),
            ({"timeout_seconds": 0.25}, 0.25, 30.0),
            ({"queue_timeout_seconds": None}, 47, None),
            ({"timeout_seconds": None, "queue_timeout_seconds": 0}, None, 0),
            ({"timeout_seconds": None, "queue_timeout_seconds": 0.25}, None, 0.25),
        ]
        for kwargs, provider_timeout, queue_timeout in cases:
            with (
                self.subTest(kwargs=kwargs),
                patch.dict(os.environ, {"V16_LLM_TIMEOUT_SECONDS": "47"}),
                patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                    "api_key": "key", "base_url": "https://llm.test", "model": "model",
                }),
                patch("services.ai_assistant.llm_gateway.RESOURCE_BUDGET.acquire") as acquire,
                patch("services.ai_assistant.llm_gateway.post_chat_completions", return_value=FakeResponse()) as post,
            ):
                acquire.return_value.__enter__.return_value = 31_000.0
                gateway = LlmGateway(retries=0, **kwargs)
                self.assertEqual({"ok": True}, gateway("research", []))
                acquire.assert_called_once_with("llm", timeout=queue_timeout, cancel_event=None)
                self.assertEqual(provider_timeout, post.call_args.kwargs["timeout"])
                self.assertEqual(31_000.0, gateway.totals()["llm_queue_wait_ms"])

    def test_unlimited_queue_cancellation_does_not_call_provider_or_retry(self):
        cancel_event = threading.Event()
        gateway = LlmGateway(timeout_seconds=None, retries=2, cancel_event=cancel_event)
        with (
            patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                "api_key": "key", "base_url": "https://llm.test", "model": "model",
            }),
            patch("services.ai_assistant.llm_gateway.RESOURCE_BUDGET.acquire", side_effect=ResourceCancelledError("llm")) as acquire,
            patch("services.ai_assistant.llm_gateway.post_chat_completions") as post,
            patch("services.ai_assistant.llm_gateway.time.sleep") as sleep,
        ):
            with self.assertRaises(LlmGatewayError) as caught:
                gateway("research", [])
        self.assertEqual("V16_CANCELLED", caught.exception.code)
        acquire.assert_called_once_with("llm", timeout=None, cancel_event=cancel_event)
        post.assert_not_called()
        sleep.assert_not_called()

    def test_unlimited_timeout_preserves_retry_count(self):
        gateway = LlmGateway(timeout_seconds=None, retries=2)
        with (
            patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                "api_key": "key", "base_url": "https://llm.test", "model": "model",
            }),
            patch("services.ai_assistant.llm_gateway.post_chat_completions", side_effect=requests.exceptions.ConnectTimeout("provider unavailable")) as post,
            patch("services.ai_assistant.llm_gateway.time.sleep"),
        ):
            with self.assertRaises(LlmGatewayError) as caught:
                gateway("research", [])
        self.assertEqual("V16_LLM_PROVIDER_FAILURE", caught.exception.code)
        self.assertEqual(3, caught.exception.attempts)
        self.assertEqual(3, post.call_count)

    def test_emits_provider_stage_without_prompt_or_secret(self):
        events = []
        gateway = LlmGateway(timeout_seconds=1, retries=0, emit_status=lambda status, detail: events.append((status, detail)))

        with (
            patch(
                "services.ai_assistant.llm_gateway.get_llm_runtime_settings",
                return_value={"api_key": "secret-key", "base_url": "https://llm.test", "model": "test-model"},
            ),
            patch("services.ai_assistant.llm_gateway.post_chat_completions", return_value=FakeResponse()),
        ):
            self.assertEqual({"ok": True}, gateway("planner", [{"role": "user", "content": "private prompt"}]))

        self.assertEqual(["llm_waiting", "llm_provider_call"], [item[0] for item in events])
        combined = "\n".join(detail for _, detail in events)
        self.assertIn("purpose=planner", combined)
        self.assertNotIn("secret-key", combined)
        self.assertNotIn("private prompt", combined)


if __name__ == "__main__":
    unittest.main()
