from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.v16.llm_gateway import V16LlmGateway  # noqa: E402


class FakeResponse:
    status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": "{\"ok\": true}"}}]}


class V16LlmGatewayStatusTests(unittest.TestCase):
    def test_emits_provider_stage_without_prompt_or_secret(self):
        events = []
        gateway = V16LlmGateway(timeout_seconds=1, retries=0, emit_status=lambda status, detail: events.append((status, detail)))

        with (
            patch(
                "services.v16.llm_gateway.get_llm_runtime_settings",
                return_value={"api_key": "secret-key", "base_url": "https://llm.test", "model": "test-model"},
            ),
            patch("services.v16.llm_gateway.post_chat_completions", return_value=FakeResponse()),
        ):
            self.assertEqual({"ok": True}, gateway("planner", [{"role": "user", "content": "private prompt"}]))

        self.assertEqual(["llm_waiting", "llm_provider_call"], [item[0] for item in events])
        combined = "\n".join(detail for _, detail in events)
        self.assertIn("purpose=planner", combined)
        self.assertNotIn("secret-key", combined)
        self.assertNotIn("private prompt", combined)


if __name__ == "__main__":
    unittest.main()
