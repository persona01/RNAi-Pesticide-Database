from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.tool_executor import ToolExecutor  # noqa: E402
from backend.tests.contract_fixtures import clarify_plan  # noqa: E402


class ToolExecutorRegistryDispatchTests(unittest.TestCase):
    def test_new_clarify_tool_dispatches(self):
        result = ToolExecutor().execute(clarify_plan("Need gene."))

        self.assertEqual("assistant.clarify", result.tool)
        self.assertEqual("Need gene.", result.metadata["message"])

    def test_unvalidated_or_legacy_plan_is_rejected(self):
        with self.assertRaisesRegex(TypeError, "ValidatedPlan"):
            ToolExecutor().execute({"tool": "clarify", "input": {"message": "Need pest."}})


if __name__ == "__main__":
    unittest.main()
