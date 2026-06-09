from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.capability_router import CapabilityRouter  # noqa: E402
from services.sql_builder import SqlBuilder  # noqa: E402
from services.trusted_slot_binder import TrustedSlotBinder  # noqa: E402


class AiScopePlanningTests(unittest.TestCase):
    def test_database_query_routes_to_sql_capability(self):
        decision = CapabilityRouter().decide(
            "List records for Spodoptera exigua and Target Gene CHS1.",
            {
                "table_hints": ["sigs"],
                "schema_matches": [],
                "entity_hints": {},
            },
        )

        self.assertEqual("database_query", decision.capability)
        self.assertTrue(decision.requires_sql)

    def test_trusted_slot_binder_extracts_species_and_gene_filters(self):
        bound = TrustedSlotBinder().bind(
            "List records for Spodoptera exigua and Target Gene CHS1.",
            {
                "table_hints": ["sigs"],
                "value_mappings": [
                    {
                        "table": "sigs",
                        "column": "Target Pest",
                        "value": "Spodoptera exigua",
                        "matched_text": "Spodoptera exigua",
                    },
                    {
                        "table": "sigs",
                        "column": "Target Gene",
                        "value": "CHS1",
                        "matched_text": "CHS1",
                    },
                ],
                "entity_hints": {},
            },
        )

        filters = bound.to_metadata().get("filters") or []
        self.assertIn({"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}, filters)
        self.assertIn({"column": "Target Gene", "operator": "=", "value": "CHS1"}, filters)

    def test_sql_builder_compiles_explicit_plan_without_shape_fallback(self):
        sql, params = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs"],
                "filters": [{"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}],
                "select": ["Target Pest", "Target Gene"],
                "group_by": [],
                "aggregations": [],
                "order_by": [],
                "limit": 50,
            }
        )

        self.assertIn("Target Pest", sql)
        self.assertEqual(["Spodoptera exigua"], params)


if __name__ == "__main__":
    unittest.main()
