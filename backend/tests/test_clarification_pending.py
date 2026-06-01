from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services import ai_service
from services.ai_service import get_ai_response
from services.clarification_gate import ClarificationDecision
from services.pending_clarification_store import PendingClarificationStore


def _components():
    return (
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(),
        Mock(is_multi_task=Mock(return_value=False)),
        Mock(),
        Mock(),
    )


class ClarificationPendingTests(unittest.TestCase):
    def setUp(self):
        ai_service._pending_store = PendingClarificationStore()

    def test_ambiguous_capability_returns_structured_options(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            response = get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        self.assertEqual("clarify", response["mode"])
        self.assertEqual("capability", response["clarification_type"])
        self.assertEqual(
            ["concept_answer", "database_query"],
            [item["value"] for item in response["clarification_options"]],
        )

    def test_capability_choice_resumes_original_query_with_forced_database_route(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        resumed = {
            "intent": "answer",
            "mode": "answer",
            "content": "resumed database query",
            "sources": [],
        }
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()), \
             patch("services.ai_service._execute_single_task", return_value=resumed) as execute_single:
            response = get_ai_response([{"role": "user", "content": "database_query"}], "session-a")

        self.assertEqual(resumed, response)
        _, kwargs = execute_single.call_args
        self.assertEqual("database_query", kwargs["forced_capability"])
        self.assertEqual("SIGS", execute_single.call_args.args[0])

    def test_pending_state_is_session_scoped(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            get_ai_response([{"role": "user", "content": "SIGS"}], "session-a")

        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()), \
             patch("services.ai_service._execute_single_task", return_value={"mode": "answer"}) as execute_single:
            get_ai_response([{"role": "user", "content": "database_query"}], "session-b")

        _, kwargs = execute_single.call_args
        self.assertIsNone(kwargs.get("forced_capability"))

    def test_expired_or_missing_pending_choice_returns_clarification_expired(self):
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=_components()):
            response = get_ai_response(
                [{"role": "user", "content": "database_query", "clarification_choice": True}],
                "session-a",
            )

        self.assertEqual("clarify", response["mode"])
        self.assertEqual("pending_clarification_expired", response["clarification_reason"])

    def test_slot_clarification_response_includes_structured_options(self):
        decision = ClarificationDecision(
            required=True,
            reason_code="ambiguous_target_pest",
            slot="Target Pest",
            question="Please choose one.",
            candidates=[
                {"label": "Species alpha", "value": "Species alpha", "aliases": ["alpha"]},
                {"label": "Species beta", "value": "Species beta", "aliases": ["beta"]},
            ],
        )

        response = ai_service._clarification_response(decision)

        self.assertEqual("slot", response["clarification_type"])
        self.assertEqual(
            ["Species alpha", "Species beta"],
            [item["value"] for item in response["clarification_options"]],
        )


if __name__ == "__main__":
    unittest.main()
