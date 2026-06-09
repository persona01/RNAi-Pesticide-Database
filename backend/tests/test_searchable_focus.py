from __future__ import annotations

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts.plan import FilterSpec  # noqa: E402
from services.searchable_focus import SearchableFocusBuilder  # noqa: E402
from tests.contract_fixtures import query_plan  # noqa: E402


class SearchableFocusTests(unittest.TestCase):
    def test_build_reads_filters_from_validated_plan_input(self):
        plan = query_plan(
            filters=(
                FilterSpec(
                    column="Target Pest",
                    operator="=",
                    value="Spodoptera exigua",
                    source_candidate_id="trusted-pest",
                ),
            )
        )

        chips = SearchableFocusBuilder().build(plan, "List Spodoptera exigua records")

        self.assertEqual(1, len(chips))
        self.assertEqual("Target Pest", chips[0]["column"])
        self.assertEqual("Spodoptera exigua", chips[0]["value"])
        self.assertEqual("validated_plan_filter", chips[0]["source"])


if __name__ == "__main__":
    unittest.main()
