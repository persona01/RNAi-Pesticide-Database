from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "tools" / "paper_evaluation" / "reader_gpt_metrics.py"
SPEC = importlib.util.spec_from_file_location("reader_gpt_metrics", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def judgment(index: int = 1) -> dict:
    return {
        "paper_index": index,
        "file_sha256": f"sha-{index}",
        "gold_record_count": 3,
        "ai_record_count": 4,
        "entity_counts": {
            name: {"tp": 2, "fp": 1, "fn": 1} for name in MODULE.ENTITY_TYPES
        },
        "record_counts": {"tp": 2, "fp": 2, "fn": 1, "uncertain": 7},
        "record_matches": [{"gold_record_id": "g1", "ai_record_id": "a1", "evidence_ids": ["e1"]}],
        "field_counts": {
            "target_gene": {"tp": 4, "fp": 1, "fn": 2, "uncertain": 9},
            "dosage": {"tp": 1, "fp": 1, "fn": 0, "uncertain": 2},
        },
        "normalization": {"correct": 3, "total": 4, "uncertain": 8},
        "error_types": {name: 1 for name in MODULE.ERROR_TYPES},
        "judgments": [{"field": "target_gene", "evidence_ids": ["e1"]}],
        "uncertain_items": [{"reason": "ambiguous", "evidence_ids": ["e2"]}],
    }


def test_prf_handles_regular_and_zero_denominators() -> None:
    assert MODULE.prf(2, 1, 2) == {
        "precision": pytest.approx(2 / 3),
        "recall": pytest.approx(1 / 2),
        "f1": pytest.approx(4 / 7),
    }
    assert MODULE.prf(0, 0, 0) == {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    with pytest.raises(ValueError, match="non-negative integer"):
        MODULE.prf(-1, 0, 0)


def test_aggregate_reports_micro_macro_fields_entities_and_traceability() -> None:
    first = judgment(1)
    second = judgment(2)
    second["record_counts"] = {"tp": 1, "fp": 0, "fn": 2, "uncertain": 100}
    second["field_counts"] = {
        "target_gene": {"tp": 2, "fp": 0, "fn": 2, "uncertain": 100}
    }
    second["normalization"] = {"correct": 1, "total": 2, "uncertain": 100}

    report = MODULE.aggregate_judgments([first, second])

    assert report["overall"]["micro_record_prf"] == {
        "tp": 3, "fp": 2, "fn": 3, "uncertain": 107,
        "precision": pytest.approx(3 / 5),
        "recall": pytest.approx(1 / 2),
        "f1": pytest.approx(6 / 11),
    }
    assert report["overall"]["macro_record_f1"] == pytest.approx((4 / 7 + 1 / 2) / 2)
    assert report["overall"]["core_entity_micro_prf"]["tp"] == 16
    assert report["overall"]["core_entity_micro_prf"]["f1"] == pytest.approx(2 / 3)
    assert report["fields"]["target_gene"]["completeness"] == pytest.approx(6 / 10)
    assert report["fields"]["target_gene"]["unsupported_field_rate"] == pytest.approx(1 / 7)
    assert report["overall"]["normalization"]["accuracy"] == pytest.approx(4 / 6)
    assert report["entities"]["rna_type"]["tp"] == 4
    assert report["error_types"]["incorrect_merge"] == 2
    assert report["papers"][0]["record_matches"] == first["record_matches"]
    assert report["papers"][0]["file_sha256"] == "sha-1"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda value: value["record_counts"].update(tp=-1), "must be non-negative"),
        (lambda value: value["record_counts"].update(tp=4), "cannot exceed"),
        (lambda value: value["normalization"].update(correct=5), "cannot exceed total"),
        (lambda value: value["field_counts"]["dosage"].pop("uncertain"), "missing count: uncertain"),
        (lambda value: value["error_types"].pop("incorrect_split"), "fixed seven-category"),
    ],
)
def test_validation_rejects_invalid_judgments(mutate, message: str) -> None:
    value = judgment()
    mutate(value)
    with pytest.raises(ValueError, match=message):
        MODULE.aggregate_judgments([value])


def test_uncertain_is_not_in_any_metric_denominator() -> None:
    value = judgment()
    value["record_counts"] = {"tp": 1, "fp": 1, "fn": 0, "uncertain": 10_000}
    value["field_counts"] = {"x": {"tp": 1, "fp": 1, "fn": 1, "uncertain": 10_000}}
    value["normalization"] = {"correct": 1, "total": 2, "uncertain": 10_000}
    report = MODULE.aggregate_judgments([value])
    assert report["overall"]["micro_record_prf"]["precision"] == 0.5
    assert report["overall"]["field_metrics"]["completeness"] == 0.5
    assert report["overall"]["field_metrics"]["unsupported_field_rate"] == 0.5
    assert report["overall"]["normalization"]["accuracy"] == 0.5


def test_cli_reads_multiple_json_and_writes_json_and_csv(tmp_path: Path) -> None:
    inputs = []
    for index in (1, 2):
        path = tmp_path / f"judgment-{index}.json"
        path.write_text(json.dumps(judgment(index)), encoding="utf-8")
        inputs.append(path)
    json_output = tmp_path / "nested" / "metrics.json"
    csv_output = tmp_path / "nested" / "metrics.csv"

    assert MODULE.main([
        *(str(path) for path in inputs),
        "--output-json", str(json_output),
        "--output-csv", str(csv_output),
    ]) == 0

    payload = json.loads(json_output.read_text(encoding="utf-8"))
    assert payload["paper_count"] == 2
    assert payload["papers"][0]["source_path"] == str(inputs[0].resolve())
    with csv_output.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert {row["section"] for row in rows} == {
        "overall", "entity", "field", "error_type", "paper"
    }
    assert any(row["section"] == "paper" and row["paper_index"] == "2" for row in rows)
