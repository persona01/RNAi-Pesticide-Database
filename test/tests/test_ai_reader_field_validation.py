from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_reader_pipeline.field_validation import validate_field_value


def test_enum_role_without_a_frozen_value_set_fails_closed():
    result = validate_field_value(
        "unbounded category",
        {"type": "string", "roles": ["enum"]},
    )

    assert result.value == ""
    assert result.reason == "schema_missing_enum_set"
