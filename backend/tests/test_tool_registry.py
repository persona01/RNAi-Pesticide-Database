from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.tool_registry import ToolRegistry  # noqa: E402


class ToolRegistryTests(unittest.TestCase):
    def test_registry_resolves_new_tool_and_legacy_alias(self):
        registry = ToolRegistry()

        self.assertEqual("data.query_records", registry.resolve_name("data.query_records"))
        self.assertEqual("data.query_records", registry.resolve_name("sql_query"))
        self.assertTrue(registry.get("data.query_records").requires_sql_compile)
        self.assertFalse(registry.get("assistant.clarify").requires_sql_compile)

    def test_unknown_tool_rejected(self):
        registry = ToolRegistry()

        self.assertIsNone(registry.resolve_name("made.up.tool"))


if __name__ == "__main__":
    unittest.main()
