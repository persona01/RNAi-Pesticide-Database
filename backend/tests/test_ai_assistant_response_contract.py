from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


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
        retriever = Mock(
            extract_hints=Mock(return_value={
                "table_hints": ["sigs"],
                "entity_hints": {},
                "value_mappings": [],
                "schema_matches": [],
            })
        )
        validator = Mock()
        executor = Mock()
        synthesizer = Mock()
        skeleton_builder = Mock(
            resolve_scope=Mock(return_value=SimpleNamespace(tables=["sigs"], reason="scope", provenance=[]))
        )
        result_normalizer = Mock()
        scheduler = Mock(execute_serial=Mock(side_effect=lambda ctx, *_args, **_kwargs: ctx))
        decision = SimpleNamespace(capability="database_query", tables=["sigs"], confidence=1.0, reason="test", requires_sql=True)

        with patch.object(ai_service._capability_router, "decide", return_value=decision):
            response = ai_service._execute_multi_task(
                query="Show one thing and then another.",
                sub_questions=[SimpleNamespace(text="first"), SimpleNamespace(text="second")],
                session_key="session-1",
                retriever=retriever,
                validator=validator,
                executor=executor,
                synthesizer=synthesizer,
                skeleton_builder=skeleton_builder,
                result_normalizer=result_normalizer,
                scheduler=scheduler,
                conversation_history=["prior turn"],
            )

        self.assertEqual("chat_qa", response["mode"])
        self.assertIn("could not process", response["content"].lower())


if __name__ == "__main__":
    unittest.main()
