import json
from typing import Any, Dict, List

from scripts.db_sync import map_extracted_to_db


def normalize_extracted_record(category: str, extracted_record: Dict[str, Any]) -> Dict[str, Any]:
    db_record = map_extracted_to_db(category, extracted_record, "")
    db_record.pop("ID", None)
    return db_record


def serialize_result_records(category: str, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [normalize_extracted_record(category, record) for record in records]


def dumps_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)

