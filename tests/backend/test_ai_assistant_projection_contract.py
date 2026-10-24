from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_assistant.contracts import (  # noqa: E402
    EvidenceCoverage,
    EvidenceItem,
    EvidenceLineage,
)
from services.ai_assistant.evidence_projection import (  # noqa: E402
    compact_params,
    judge_facts,
    planner_evidence_summary,
)


def evidence(
    tool: str,
    facts: dict[str, Any],
    *,
    source_params: dict[str, Any] | None = None,
) -> EvidenceItem:
    return EvidenceItem(
        id="projection:e1",
        round=1,
        kind="content_evidence",
        status="ok",
        tool=tool,
        source_params=source_params or {},
        summary="projection contract fixture",
        facts=facts,
        coverage=EvidenceCoverage(executed_tables=("sigs",)),
        lineage=EvidenceLineage(task_id="task-1", tool_call_id="call-1"),
    )


class V16ProjectionContractTests(unittest.TestCase):
    def test_rows_projection_preserves_requested_field_after_twelfth_column(self):
        row = {f"column_{index}": f"value-{index}" for index in range(1, 13)}
        row["phenotypic_result"] = "High mortality"
        item = evidence(
            "rows_by_filters",
            {
                "rows": [row],
                "returned_count": 1,
                "total_count": 1,
                "offset": 0,
            },
            source_params={"field_concepts": ["phenotypic_result"]},
        )

        projected_row = judge_facts(item)["sampled_rows"][0]

        self.assertEqual("High mortality", projected_row["phenotypic_result"])

    def test_compact_params_preserves_search_fields(self):
        params = {
            "query": "LC50",
            "search_fields": ["lc50", "notes"],
            "internal_debug_flag": True,
        }

        projected = compact_params(params)

        self.assertEqual(["lc50", "notes"], projected["search_fields"])
        self.assertNotIn("internal_debug_flag", projected)

    def test_effect_projection_preserves_direction(self):
        item = evidence(
            "effect_numeric_extract",
            {
                "effect_records": [
                    {
                        "record_id": "SIGS-1",
                        "metric": "relative_mrna_level",
                        "value": 0.35,
                        "unit": "ratio",
                        "direction": "decrease",
                    }
                ]
            },
        )

        projected = judge_facts(item)["numeric_items_top"][0]

        self.assertEqual("decrease", projected["direction"])

    def test_planner_preview_includes_rows(self):
        item = evidence(
            "rows_by_filters",
            {
                "rows": [
                    {
                        "id": "SIGS-1",
                        "target_gene": "Snf7",
                        "phenotypic_result": "High mortality",
                    }
                ]
            },
        )

        preview = planner_evidence_summary(item)["preview_values"]

        self.assertEqual("SIGS-1", preview[0]["id"])
        self.assertEqual("High mortality", preview[0]["phenotypic_result"])

    def test_planner_preview_includes_effect_records(self):
        item = evidence(
            "effect_numeric_extract",
            {
                "effect_records": [
                    {
                        "record_id": "SIGS-2",
                        "metric": "relative_mrna_level",
                        "value": 0.42,
                        "direction": "decrease",
                    }
                ]
            },
        )

        preview = planner_evidence_summary(item)["preview_values"]

        self.assertEqual("SIGS-2", preview[0]["record_id"])
        self.assertEqual("decrease", preview[0]["direction"])

    def test_planner_preview_includes_comparisons(self):
        item = evidence(
            "compare_counts_between_scopes",
            {
                "comparisons": [
                    {
                        "left_label": "Coleoptera",
                        "left_count": 120,
                        "right_label": "Lepidoptera",
                        "right_count": 95,
                    }
                ]
            },
        )

        preview = planner_evidence_summary(item)["preview_values"]

        self.assertEqual(120, preview[0]["left_count"])
        self.assertEqual(95, preview[0]["right_count"])


if __name__ == "__main__":
    unittest.main()
