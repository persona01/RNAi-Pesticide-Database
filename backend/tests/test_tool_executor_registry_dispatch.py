from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.tool_executor import ToolExecutor  # noqa: E402


class ToolExecutorRegistryDispatchTests(unittest.TestCase):
    def test_new_clarify_tool_dispatches(self):
        result = ToolExecutor().execute({"tool": "assistant.clarify", "input": {"message": "Need gene."}})

        self.assertEqual("assistant.clarify", result.tool)
        self.assertEqual("Need gene.", result.extra["message"])

    def test_legacy_clarify_alias_still_dispatches(self):
        result = ToolExecutor().execute({"tool": "clarify", "message": "Need pest."})

        self.assertEqual("clarify", result.tool)
        self.assertEqual("Need pest.", result.extra["message"])


if __name__ == "__main__":
    unittest.main()
