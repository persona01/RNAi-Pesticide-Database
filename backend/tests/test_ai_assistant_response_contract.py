from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

import services.ai_service as ai_service
from services.response_synthesizer import ResponseSynthesizer
from services.tool_executor import ToolResult


class AiAssistantResponseContractTests(unittest.TestCase):
    def _run_node(self, script: str) -> dict:
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            cwd=str(REPO_ROOT),
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(result.stdout.strip())

    def test_build_assistant_message_keeps_sql_parts_even_with_markdown(self):
        payload = self._run_node(
            """
            import { buildAssistantMessage } from './src/components/AIassistant/assistantResponseAdapter.js';

            const message = buildAssistantMessage({
              mode: 'answer',
              content: 'Found 1 record.',
              markdown: '## Summary\\n\\nFound 1 record.',
              sql_query: 'SELECT * FROM sigs',
              sql_result: { columns: ['Target Pest'], rows: [{ 'Target Pest': 'A' }] },
              searchable_focus: [{ column: 'Target Pest', value: 'A' }],
              metadata: { tables: ['sigs'] },
            });

            console.log(JSON.stringify({
              parts: (message.parts || []).map((part) => part.type),
              has_sql_data: Boolean((message.parts || []).find((part) => part.type === 'sql' && part.data)),
              label: message.searchableFocus?.[0]?.label || '',
            }));
            """
        )

        self.assertEqual(["text", "sql"], payload["parts"])
        self.assertTrue(payload["has_sql_data"])
        self.assertIn("Target Pest", payload["label"])
        self.assertTrue(payload["label"].endswith("A"))

    def test_build_assistant_message_exposes_sql_errors(self):
        payload = self._run_node(
            """
            import { buildAssistantMessage } from './src/components/AIassistant/assistantResponseAdapter.js';

            const message = buildAssistantMessage({
              mode: 'sql_error',
              content: 'Could not execute SQL.',
              sql_query: 'SELECT * FROM sigs',
              sql_error: 'Permission denied.',
            });

            const sqlPart = (message.parts || []).find((part) => part.type === 'sql');
            console.log(JSON.stringify({
              parts: (message.parts || []).map((part) => part.type),
              error: sqlPart?.error || '',
              has_data: Boolean(sqlPart?.data),
            }));
            """
        )

        self.assertEqual(["text", "sql"], payload["parts"])
        self.assertEqual("Permission denied.", payload["error"])
        self.assertFalse(payload["has_data"])

    def test_multi_task_pipeline_accepts_conversation_history(self):
        plan = {
            "id": "p1",
            "question": "first",
            "dependency": "independent",
            "tool": "sql_query",
            "task_type": "list",
            "tables": ["sigs"],
            "filters": [],
            "select": ["Target Gene"],
            "group_by": [],
            "aggregations": [],
            "order_by": [],
            "limit": 50,
            "metadata": {},
        }
        ctx = SimpleNamespace(
            query="Show one thing and then another.",
            plan_generation_trace={
                "planning_trace_version": 2,
                "plan_type": "multi",
                "validated_subplans": [plan],
                "subplans": [plan],
                "merge_plan": {"mode": "sections", "order": ["p1"]},
            },
            bound=None,
            semantic_ir=None,
            llm_plan=plan,
            validated_plan=plan,
            trusted_constraints={},
            route_prior={},
            validation_errors=[],
            repair_attempted=False,
            repair_status="",
            repaired_plan=None,
            rejected_llm_edits=[],
            sql_compile_status={},
            slot_fixes=[],
        )
        executor = Mock(
            execute=Mock(return_value=ToolResult(tool="sql_query", columns=["Target Gene"], rows=[{"Target Gene": "abc"}]))
        )
        synthesizer = Mock()
        synthesizer.synthesize_multi.return_value = {
            "intent": "chat_qa",
            "mode": "sql_result",
            "content": "multi ok",
            "markdown": "multi ok",
            "sources": [],
            "metadata": {"answer_mode": "multi_sql_result"},
        }

        response = ai_service._execute_planned_multi_task(
            ctx=ctx,
            executor=executor,
            synthesizer=synthesizer,
            result_normalizer=ai_service.ResultNormalizer(),
            conversation_history=["prior turn"],
            timings=ai_service._new_timings(),
        )

        self.assertEqual("sql_result", response["mode"])
        self.assertTrue(response["metadata"]["multi_task"])
        synthesizer.synthesize_multi.assert_called_once()
        self.assertEqual(["prior turn"], synthesizer.synthesize_multi.call_args.kwargs["conversation_history"])


if __name__ == "__main__":
    unittest.main()
