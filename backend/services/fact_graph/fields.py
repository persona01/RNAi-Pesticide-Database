"""Read all physical field names from the existing schema authority."""
import json
from functools import lru_cache
from pathlib import Path

from services.ai_reader_pipeline.policy import database_field_map_for_category


@lru_cache(maxsize=1)
def registry():
    return json.loads((Path(__file__).resolve().parents[2] / "config/schema_registry.json").read_text(encoding="utf-8"))


def metadata(category):
    source = registry()
    return {**source["base_fields"], **source.get("specific_fields", {}).get(category, {})}


def logical_record(category, record):
    result = {}
    for logical, physical in database_field_map_for_category(category).items():
        logical_value, physical_value = record.get(logical), record.get(physical)
        if logical_value not in (None, "") and physical_value not in (None, "") and logical_value != physical_value:
            raise ValueError(f"Conflicting field aliases: {logical}")
        value = logical_value if logical_value not in (None, "") else physical_value
        if value not in (None, ""):
            result[logical] = value
    return result
