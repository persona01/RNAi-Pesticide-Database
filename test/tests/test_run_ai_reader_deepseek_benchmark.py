from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).resolve().parents[2]
    / "tools"
    / "paper_evaluation"
    / "run_ai_reader_deepseek_v4_benchmark.py"
)
SPEC = importlib.util.spec_from_file_location("deepseek_v4_benchmark", MODULE_PATH)
assert SPEC and SPEC.loader
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


class FakeProcessor:
    def extract_records(self):
        return "single-pass"


def test_default_papers_cover_the_complete_ten_paper_development_set():
    assert benchmark.DEFAULT_PAPERS == tuple(range(1, 11))
    assert set(benchmark.PAPER_METADATA) == set(benchmark.DEFAULT_PAPERS)


def test_retired_full_variant_is_rejected():
    processor = FakeProcessor()
    with pytest.raises(RuntimeError, match="retired"):
        benchmark.configure_processor_variant(processor, "full")


def test_single_pass_variant_keeps_production_dispatch():
    processor = FakeProcessor()
    benchmark.configure_processor_variant(processor, "single_pass")
    assert "extract_records" not in processor.__dict__
    assert processor.extract_records() == "single-pass"


def test_atomic_json_write_creates_valid_utf8_json(tmp_path):
    destination = tmp_path / "nested" / "result.json"
    benchmark.atomic_write_json(destination, {"label": "文献", "value": 1})
    assert json.loads(destination.read_text(encoding="utf-8")) == {
        "label": "文献",
        "value": 1,
    }
