from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "tools" / "paper_evaluation" / "freeze_and_export.py"
SPEC = importlib.util.spec_from_file_location("freeze_and_export", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_parse_numeric_handles_lengths_and_percentages() -> None:
    assert MODULE.parse_numeric("613 bp") == 613
    assert MODULE.parse_numeric("37%", percent=True) == 37
    assert MODULE.parse_numeric("101%", percent=True) is None
    assert MODULE.parse_numeric("N/A") is None


def test_value_status_distinguishes_missing_valid_and_noncanonical() -> None:
    assert MODULE.value_status("", kind="rna_length") == "missing"
    assert MODULE.value_status("250 bp", kind="rna_length") == "valid"
    assert MODULE.value_status("not reported", kind="rna_length") == "missing"
    assert MODULE.value_status("N/A", kind="gc_content") == "missing"
    assert MODULE.value_status("N/A", kind="knockdown_efficiency") == "missing"
    assert MODULE.value_status("High", kind="knockdown_efficiency") == "valid"
    assert MODULE.value_status("High (88%)", kind="knockdown_efficiency") == "noncanonical"
    assert MODULE.value_status("Ineffective", kind="phenotype_efficiency") == "valid"
