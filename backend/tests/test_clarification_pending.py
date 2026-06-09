from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services import ai_service
from services.contracts import AnswerResponse, ErrorResponse
from services.pending_clarification_store import PendingClarificationStore

def _get_ai_response(messages, session_key="default", plan_only=False):
    """Collect final result from run_ai_pipeline (replaces deleted get_ai_response)."""
    result = None
    for event in ai_service.run_ai_pipeline(messages, session_key, plan_only):
        if event.get("type") == "result":
            result = event.get("data")
    return result or ErrorResponse(
        contract_version="2.0",
        request_id="missing",
        code="NO_RESPONSE",
        message="No response generated.",
        retryable=False,
    )



def _components():
    return tuple(Mock() for _ in range(8))


def _stream_result(response_dict):
    """Helper: returns a generator that yields a single result event."""
    def _gen(*args, **kwargs):
        yield {"type": "result", "data": response_dict}
    return _gen


class ClarificationPendingTests(unittest.TestCase):
    def setUp(self):
        ai_service._pending_store = PendingClarificationStore()

    def test_ambiguous_capability_returns_structured_options(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            response = _get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        self.assertEqual("clarification", response.kind)
        self.assertEqual(
            ["concept_answer", "database_query"],
            [item["value"] for item in response.options],
        )

    def test_capability_choice_resumes_original_query_with_forced_database_route(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            _get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        resumed = AnswerResponse(
            contract_version="2.0",
            request_id="req-resumed",
            content="resumed database query",
            markdown="resumed database query",
        )
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()), \
             patch("services.ai_service._execute_single_task_stream", side_effect=_stream_result(resumed)) as execute_stream:
            response = _get_ai_response([{"role": "user", "content": "database_query"}], "session-a")

        self.assertEqual(resumed, response)
        _, kwargs = execute_stream.call_args
        self.assertEqual("database_query", kwargs["forced_capability"])
        self.assertEqual("SIGS", execute_stream.call_args.args[0])

    def test_pending_state_is_session_scoped(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            _get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        response = AnswerResponse(
            contract_version="2.0",
            request_id="req-session-b",
            content="answer",
            markdown="answer",
        )
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()), \
             patch("services.ai_service._execute_single_task_stream", side_effect=_stream_result(response)) as execute_stream:
            _get_ai_response([{"role": "user", "content": "database_query"}], "session-b")

        _, kwargs = execute_stream.call_args
        self.assertIsNone(kwargs.get("forced_capability"))

    def test_expired_or_missing_pending_choice_returns_clarification_expired(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            response = _get_ai_response(
                [{"role": "user", "content": "database_query", "clarification_choice": True}],
                "session-a",
            )

        self.assertEqual("clarification", response.kind)
        self.assertEqual("pending_clarification_expired", response.metadata["reason"])



if __name__ == "__main__":
    unittest.main()
