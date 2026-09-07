from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "tools" / "paper_evaluation" / "prepare_reader_review.py"
SPEC = importlib.util.spec_from_file_location("prepare_reader_review", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_gold_template_is_blinded_and_evidence_first() -> None:
    manifest = {"file_name": "1.pdf", "file_sha256": "abc"}
    payload = MODULE.gold_template(1, manifest)
    assert payload["review_boundary"] == "paper_only_blinded_to_ai_and_database"
    assert payload["evidence_spans"] == []
    assert payload["gold_records"] == []
    assert "ai" not in payload


def test_judgment_template_has_fixed_error_taxonomy() -> None:
    manifest = {"file_sha256": "abc"}
    payload = MODULE.judgment_template(1, manifest, {"record_count": 2})
    assert payload["ai_record_count"] == 2
    assert set(payload["entity_counts"]) == {
        "strategy_category",
        "target_pest",
        "target_gene",
        "rna_type",
    }
    assert len(payload["error_types"]) == 7
