from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from pydantic import TypeAdapter, ValidationError


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import services.ai_service as ai_service  # noqa: E402
from services.contracts import AnswerResponse, AssistantResponse, ToolSuccess  # noqa: E402
from backend.tests.contract_fixtures import REQUEST_ID, query_plan  # noqa: E402


class AiAssistantResponseContractTests(unittest.TestCase):
    def test_response_union_rejects_legacy_mode_and_unknown_fields(self):
        adapter = TypeAdapter(AssistantResponse)
        with self.assertRaises(ValidationError):
            adapter.validate_python(
                {
                    "contract_version": "2.0",
                    "request_id": REQUEST_ID,
                    "kind": "answer",
                    "content": "ok",
                    "markdown": "ok",
                    "mode": "answer",
                }
            )

    def test_multi_task_pipeline_accepts_conversation_history(self):
        plan = query_plan()
        ctx = SimpleNamespace(
            request_id=REQUEST_ID,
            query="Show one thing and then another.",
            plan_generation_trace={"plan_type": "multi"},
            validated_plans=[plan],
        )
        executor = Mock(
            execute=Mock(
                return_value=ToolSuccess(
                    contract_version="2.0",
                    request_id=REQUEST_ID,
                    tool="data.query_records",
                    result_kind="rows",
                    subplan_id="p1",
                    columns=("Target Gene",),
                    rows=({"Target Gene": "abc"},),
                )
            )
        )
        synthesizer = Mock()
        synthesizer.synthesize_multi.return_value = AnswerResponse(
            contract_version="2.0",
            request_id=REQUEST_ID,
            content="multi ok",
            markdown="multi ok",
        )
        ai_service._plan_graph_executor = None

        response = ai_service._execute_planned_multi_task(
            ctx=ctx,
            executor=executor,
            synthesizer=synthesizer,
            result_normalizer=ai_service.ResultNormalizer(),
            conversation_history=["prior turn"],
            timings=ai_service._new_timings(),
        )

        self.assertEqual("answer", response.kind)
        self.assertTrue(response.metadata["multi_task"])
        self.assertEqual(["prior turn"], synthesizer.synthesize_multi.call_args.kwargs["conversation_history"])


if __name__ == "__main__":
    unittest.main()
