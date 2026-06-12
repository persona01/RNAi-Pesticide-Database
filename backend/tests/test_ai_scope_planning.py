from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.capability_router import CapabilityRouter  # noqa: E402
from services.analytic_intent import AnalyticIntentResolver  # noqa: E402
from services.sql_builder import SqlBuilder  # noqa: E402
from services.trusted_slot_binder import TrustedSlotBinder  # noqa: E402
from services.contracts.plan import FilterSpec  # noqa: E402
from backend.tests.contract_fixtures import query_plan  # noqa: E402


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

    def test_semantic_ir_routes_pure_concepts_to_answer(self):
        ir = AnalyticIntentResolver().resolve("Do not open page. What is VIGS?", {"table_hints": ["sigs"]})

        self.assertEqual("concept_answer", ir.route)
        self.assertEqual("concept_answer", ir.capability)
        self.assertFalse(ir.requires_sql)
        self.assertEqual("answer", ir.output_mode)
        self.assertEqual("navigation_blocked", ir.blocking_reason)

    def test_semantic_ir_routes_schema_queries_to_lookup(self):
        ir = AnalyticIntentResolver().resolve("Which columns can I query in the higs table?", {"table_hints": ["higs"]})

        self.assertEqual("lookup_schema", ir.route)
        self.assertEqual("database_query", ir.capability)
        self.assertTrue(ir.requires_sql)
        self.assertEqual("table", ir.output_mode)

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
        self.assertTrue(any(item.get("column") == "Target Pest" and item.get("value") == "Spodoptera exigua" for item in filters))
        self.assertTrue(any(item.get("column") == "Target Gene" and item.get("value") == "CHS1" for item in filters))
        self.assertTrue(all(item.get("source_candidate_id") for item in filters))

    def test_sql_builder_compiles_explicit_plan_without_shape_fallback(self):
        compiled = SqlBuilder().build(
            query_plan(
                filters=(
                    FilterSpec(
                        column="Target Pest",
                        operator="=",
                        value="Spodoptera exigua",
                        source_candidate_id="candidate-pest-1",
                    ),
                )
            )
        )

        self.assertIn("Target Gene", compiled.sql)
        self.assertEqual(("Spodoptera exigua",), compiled.params)
        self.assertEqual("p1", compiled.source_plan_id)


if __name__ == "__main__":
    unittest.main()
