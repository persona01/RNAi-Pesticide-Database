from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from api import ai_routes  # noqa: E402
from services.contracts import AnswerResponse  # noqa: E402
from services.ai_service import run_ai_pipeline  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    ComposerOutput,
    JudgeOutput,
    SessionState,
    StageTimings,
    WorkflowResult,
)
from services.ai_assistant.session import SessionStore  # noqa: E402
from services.ai_assistant.workflow import AssistantWorkflowError  # noqa: E402


def workflow_answer(question: str, answer: str, *, followups: tuple[str, ...] = ()) -> WorkflowResult:
    return WorkflowResult(
        request_id="req-entry-cleanup",
        question=question,
        terminal="answer",
        tasks=(),
        compiled_tool_calls=(),
        evidence=(),
        judge=JudgeOutput(tasks=()),
        answer=ComposerOutput(
            answer=answer,
            claims=(),
            confidence="high",
        ),
        followup_questions=followups,
        rounds=(),
        timings=StageTimings(),
        stop_reason="answered",
        session_state=SessionState(session_id="entry-cleanup"),
    )


class MixedWorkflow:
    def __init__(self, question: str, answer: str):
        self.question = question
        self.answer = answer
        self.run_questions: list[str] = []

    def run(self, question: str, **_kwargs):
        self.run_questions.append(question)
        return workflow_answer(question, self.answer)


class EvidenceWorkflow:
    def __init__(self, answer: str, *, followups: tuple[str, ...] = ()):
        self.answer = answer
        self.followups = followups
        self.run_questions: list[str] = []

    def run(self, question: str, **_kwargs):
        self.run_questions.append(question)
        return workflow_answer(question, self.answer, followups=self.followups)


class FailingWorkflow:
    def run(self, *_args, **_kwargs):
        raise AssistantWorkflowError("planner", "NO_EXECUTABLE_CALLS", "Planner failed.")


class Gate:
    def release(self):
        return None


class V16EntryResponsibilityCleanupTests(unittest.TestCase):
    def test_mixed_request_uses_one_workflow_with_the_unmodified_question(self):
        question = "Explain LC50 and list the LC50 records in the database."
        workflow = MixedWorkflow(question, "Workflow-owned answer")

        with (
            patch("services.ai_service._new_assistant_workflow", return_value=workflow),
            patch("services.ai_service.call_answer_llm") as answer_llm,
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": question}],
                    session_key="entry-cleanup-mixed",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual([question], workflow.run_questions)
        self.assertEqual("Workflow-owned answer", response.content)
        answer_llm.assert_not_called()

    def test_session_history_does_not_rewrite_the_user_message(self):
        workflow = EvidenceWorkflow("answer")
        state = SessionState(
            session_id="entry-cleanup-clarification",
            last_question="Which target gene has the most records?",
        )

        with (
            patch("services.ai_service._new_assistant_workflow", return_value=workflow),
        ):
            list(
                run_ai_pipeline(
                    [
                        {
                            "role": "user",
                            "content": "Across all categories.",
                            "clarification_choice": True,
                        }
                    ],
                    session_key="entry-cleanup-clarification",
                    request_id="req-entry-cleanup",
                    _assistant_locked_state=state,
                )
            )

        self.assertEqual(["Across all categories."], workflow.run_questions)

    def test_export_wording_reaches_the_workflow_instead_of_being_rejected(self):
        question = "Enumerate all database records for LC50."
        workflow = EvidenceWorkflow("bounded workflow answer")

        with (
            patch("services.ai_service.assistant_anti_exfil_enabled", return_value=True),
            patch("services.ai_service._new_assistant_workflow", return_value=workflow),
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": question}],
                    session_key="entry-cleanup-export-wording",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual("answer", response.kind)
        self.assertEqual([question], workflow.run_questions)

    def test_workflow_answer_is_not_replaced_by_a_post_composer_text_gate(self):
        answer = "\n".join(f"| row {index} | value |" for index in range(10))
        workflow = EvidenceWorkflow(answer)

        with (
            patch("services.ai_service.assistant_anti_exfil_enabled", return_value=True),
            patch("services.ai_service._new_assistant_workflow", return_value=workflow),
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": "Show the bounded result."}],
                    session_key="entry-cleanup-post-composer",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual(answer, response.content)

    def test_evidence_response_keeps_only_workflow_followups(self):
        workflow = EvidenceWorkflow(
            "answer",
            followups=("Workflow followup one?", "Workflow followup two?"),
        )

        with (
            patch("services.ai_service._new_assistant_workflow", return_value=workflow),
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": "Show records."}],
                    session_key="entry-cleanup-followups",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual(
            ("Workflow followup one?", "Workflow followup two?"),
            response.followup_questions,
        )

    def test_entry_does_not_invent_followups_when_the_owner_returns_none(self):
        with (
            patch("services.ai_service._new_assistant_workflow") as workflow_factory,
            patch("services.ai_service.call_answer_llm", return_value="Concept answer."),
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": "What is SIGS?"}],
                    session_key="entry-cleanup-concept-followups",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual((), response.followup_questions)
        workflow_factory.assert_not_called()

    def test_workflow_failure_is_reported_without_rewriting_the_question(self):
        with (
            patch("services.ai_service._new_assistant_workflow", return_value=FailingWorkflow()),
        ):
            events = list(
                run_ai_pipeline(
                    [{"role": "user", "content": "Show records."}],
                    session_key="entry-cleanup-failure",
                    request_id="req-entry-cleanup",
                )
            )

        response = [event["data"] for event in events if event.get("type") == "result"][-1]
        self.assertEqual("error", response.kind)
        self.assertEqual("NO_EXECUTABLE_CALLS", response.code)

    def test_session_store_does_not_add_a_second_per_session_gate(self):
        store = SessionStore()
        first_entered = threading.Event()
        release_first = threading.Event()
        second_entered = threading.Event()

        def first_request():
            with store.request("session:shared"):
                first_entered.set()
                release_first.wait(timeout=1)

        def second_request():
            first_entered.wait(timeout=1)
            with store.request("session:shared"):
                second_entered.set()

        first = threading.Thread(target=first_request)
        second = threading.Thread(target=second_request)
        first.start()
        second.start()
        self.assertTrue(first_entered.wait(timeout=1))
        try:
            self.assertTrue(second_entered.wait(timeout=0.2))
        finally:
            release_first.set()
            first.join(timeout=1)
            second.join(timeout=1)

    def test_requests_without_session_id_do_not_share_ip_session_state(self):
        app = Flask(__name__)
        app.register_blueprint(ai_routes.ai_bp, url_prefix="/api")
        app.config["TESTING"] = True
        admitted_session_keys: list[str] = []

        def acquire_gate(session_key: str):
            admitted_session_keys.append(session_key)
            return Gate()

        def response_stream(*_args, request_id=None, **_kwargs):
            yield {
                "type": "result",
                "data": AnswerResponse(
                    contract_version="2.0",
                    request_id=request_id or "req",
                    content="answer",
                    markdown="answer",
                ),
            }

        with (
            patch.object(ai_routes, "_apply_rate_limit", return_value=None),
            patch.object(ai_routes, "try_acquire_session_gate", side_effect=acquire_gate),
            patch.object(ai_routes, "get_ai_response_stream", side_effect=response_stream),
        ):
            client = app.test_client()
            for _ in range(2):
                response = client.post(
                    "/api/ai/chat/stream",
                    json={"messages": [{"role": "user", "content": "question"}]},
                    buffered=True,
                )
                self.assertEqual(200, response.status_code)

        self.assertEqual(2, len(admitted_session_keys))
        self.assertNotEqual(admitted_session_keys[0], admitted_session_keys[1])
        self.assertTrue(all(key.startswith("anonymous:") for key in admitted_session_keys))


if __name__ == "__main__":
    unittest.main()
