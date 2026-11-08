from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from services.ai_assistant.workbench_tools import _material_rows
from services.workbench.contracts import Material
from services.workbench.materials import WorkbenchError, content_hash, normalize_experiment


def test_experiment_fields_are_named_the_way_comparisons_read_them():
    normalized = normalize_experiment({
        "target_gene": " Snf7 ", "target_pest": "Spodoptera exigua", "rna_type": "siRNA",
        "sequence": "acg ttg caa", "delivery": "feeding",
        "efficacy": {"endpoint": "Mortality", "value": 85, "unit": "%"},
    })
    record = normalized["record"]
    assert record["target_gene"] == "Snf7"
    assert record["target_pest"] == "Spodoptera exigua"
    assert record["rna_type"] == "siRNA"
    assert record["sequence"] == "ACGTTGCAA"
    assert record["sequence_length"] == 9
    assert record["delivery_material"] == "feeding"
    assert record["Mortality"] == "85%"
    assert record["efficacy_endpoint"] == "Mortality"
    assert normalized["provided_fields"] == [
        "target_gene", "target_pest", "rna_type", "sequence", "delivery", "efficacy"]


@pytest.mark.parametrize("endpoint", ["Control efficacy", "Relative mRNA level"])
def test_removed_endpoints_are_rejected(endpoint):
    with pytest.raises(WorkbenchError):
        normalize_experiment({"efficacy": {"endpoint": endpoint, "value": 72.5, "unit": "%"}})


@pytest.mark.parametrize("source", [
    {},
    {"sequence": "ACGTX"},
    {"sequence": ">"},
    {"rna_type": "mRNA"},
    {"efficacy": {"endpoint": "Unknown", "value": 1, "unit": "%"}},
    {"efficacy": {"endpoint": "Mortality", "value": 120, "unit": "%"}},
    {"efficacy": {"endpoint": "Mortality", "value": -1, "unit": "%"}},
    {"efficacy": {"endpoint": "Mortality"}},
    {"target_gene": "   "},
    {"unexpected": "field"},
])
def test_invalid_experiment_input_is_rejected(source):
    with pytest.raises(WorkbenchError):
        normalize_experiment(source)


def test_experiment_material_becomes_one_user_supplied_evidence_row():
    source = {"target_gene": "Snf7", "sequence": "ACGTACGTACGTA",
              "efficacy": {"endpoint": "Mortality", "value": 80, "unit": "%"}}
    material = Material(
        id="m1", kind="experiment", title="Snf7", source=source,
        content_hash=content_hash({"kind": "experiment", "source": source}),
        normalized=normalize_experiment(source),
    )
    context = SimpleNamespace(report_id="r1", snapshot=SimpleNamespace(created_at="2026-10-30T00:00:00+00:00"))
    rows = _material_rows(context, material)
    assert len(rows) == 1
    row = rows[0]
    assert row.source_kind == "user_material"
    assert row.validation_status == "user_provided"
    assert row.material_ids == ("m1",)
    assert row.data["target_gene"] == "Snf7"
    assert row.data["sequence"] == "ACGTACGTACGTA"
    assert row.data["Mortality"] == "80%"
    assert row.positive_basis is None
    assert {item["field"] for item in row.source_locators} == {"target_gene", "sequence", "efficacy"}
    assert "no database or model check" in row.limitations[0]
