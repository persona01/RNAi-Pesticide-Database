from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.semantic_frame_policy import (  # noqa: E402
    FrameItem,
    _extract_relations,
    _match_field_aliases,
    _match_operation_terms,
)


class SemanticFramePolicyTests(unittest.TestCase):
    def test_chinese_field_aliases_and_operations_match(self):
        query = "比较不同发育阶段的敲低效率"

        fields = _match_field_aliases(query)
        operations = _match_operation_terms(query)

        self.assertIn("Pest Developmental Stage", {item.value for item in fields})
        self.assertIn("Knockdown Efficiency", {item.value for item in fields})
        self.assertIn("compare", {item.value for item in operations})

    def test_relation_fields_are_deduped_and_confidence_filtered(self):
        fields = [
            FrameItem("Knockdown Efficiency", "schema_index", 0.93),
            FrameItem("Target Gene", "schema_index", 0.57),
            FrameItem("Target Gene", "field_alias_rule", 0.88),
            FrameItem("DOI", "schema_index", 0.55),
            FrameItem("Knockdown Efficiency", "field_alias_rule", 0.88),
            FrameItem("Target Gene", "field_alias_rule", 0.88),
        ]

        relations = _extract_relations(
            "Which target gene has the highest knockdown efficiency?",
            fields,
        )

        self.assertEqual(
            [{"relation": "ranked_by", "fields": ["Knockdown Efficiency", "Target Gene"], "source": "surface_relation_rule"}],
            relations,
        )


if __name__ == "__main__":
    unittest.main()
