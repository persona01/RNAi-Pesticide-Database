from __future__ import annotations

import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from api import ai_routes  # noqa: E402
from services.contracts import AnswerResponse  # noqa: E402


class FakeGate:
    def __init__(self):
        self.released = False

    def release(self):
        self.released = True


class FakeLogger:
    def exception(self, *_args, **_kwargs):
        return None


def sse_payloads(response):
    payloads = []
    for chunk in response.iter_encoded():
        text = chunk.decode("utf-8")
        for block in text.split("\n\n"):
            if block.startswith("data: "):
                payloads.append(json.loads(block[len("data: "):]))
    return payloads


class AiRoutesSseQueueTests(unittest.TestCase):
    def make_app(self):
        app = Flask(__name__)
        app.register_blueprint(ai_routes.ai_bp, url_prefix="/api")
        app.config["TESTING"] = True
        return app

    def post_stream(self, app):
        return app.test_client().post(
            "/api/ai/chat/stream",
            json={"messages": [{"role": "user", "content": "q"}], "session_id": "s"},
            buffered=False,
        )

    def test_slow_worker_emits_still_running_before_terminal(self):
        app = self.make_app()

        def fake_stream(*_args, **_kwargs):
            time.sleep(0.05)
            yield {
                "type": "result",
                "data": AnswerResponse(
                    contract_version="2.0",
                    request_id="req",
                    content="done",
                    markdown="done",
                ),
            }

        with (
            patch.object(ai_routes, "SSE_HEARTBEAT_SECONDS", 0.01),
            patch.object(ai_routes, "try_acquire_session_gate", return_value=FakeGate()),
            patch.object(ai_routes, "get_ai_response_stream", side_effect=fake_stream),
            patch.object(ai_routes.logging, "getLogger", return_value=FakeLogger()),
        ):
            payloads = sse_payloads(self.post_stream(app))

        events = [item["event"] for item in payloads]
        statuses = [item["payload"]["status"] for item in payloads if item["event"] == "status"]
        self.assertIn("still_running", statuses)
        self.assertEqual("complete", events[-1])
        self.assertEqual(list(range(len(payloads))), [item["sequence"] for item in payloads])

    def test_worker_exception_becomes_failed_terminal(self):
        app = self.make_app()

        def fake_stream(*_args, **_kwargs):
            raise RuntimeError("boom")
            yield

        with (
            patch.object(ai_routes, "SSE_HEARTBEAT_SECONDS", 0.01),
            patch.object(ai_routes, "try_acquire_session_gate", return_value=FakeGate()),
            patch.object(ai_routes, "get_ai_response_stream", side_effect=fake_stream),
        ):
            payloads = sse_payloads(self.post_stream(app))

        self.assertEqual("failed", payloads[-1]["event"])
        self.assertEqual("STREAM_FAILURE", payloads[-1]["payload"]["code"])
        self.assertEqual(1, sum(item["event"] in {"complete", "failed"} for item in payloads))

    def test_client_close_does_not_release_gate_before_worker_finishes(self):
        app = self.make_app()
        gate = FakeGate()
        worker_can_finish = threading.Event()

        def fake_stream(*_args, **_kwargs):
            worker_can_finish.wait(timeout=1)
            yield {
                "type": "result",
                "data": AnswerResponse(
                    contract_version="2.0",
                    request_id="req",
                    content="done",
                    markdown="done",
                ),
            }

        with (
            patch.object(ai_routes, "SSE_HEARTBEAT_SECONDS", 0.01),
            patch.object(ai_routes, "try_acquire_session_gate", return_value=gate),
            patch.object(ai_routes, "get_ai_response_stream", side_effect=fake_stream),
        ):
            response = self.post_stream(app)
            chunks = response.iter_encoded()
            next(chunks)
            next(chunks)
            response.close()
            self.assertFalse(gate.released)
            worker_can_finish.set()
            time.sleep(0.08)
            self.assertTrue(gate.released)


if __name__ == "__main__":
    unittest.main()
