"""Frozen exchange artifacts must stay in sync with compiler output."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def test_frozen_json_schemas_and_fixtures():
    jsonschema = pytest.importorskip("jsonschema")
    from referencing import Registry, Resource
    from services.fact_graph.schema import PREDICATES, NODE_TYPES
    config = ROOT / "backend/config"
    names = ("source_locator.schema.json", "ai_reader_cpr_v2.schema.json", "fact_graph_v1.schema.json")
    schemas = {name: json.loads((config / name).read_text(encoding="utf-8")) for name in names}
    registry = Registry().with_resources((name, Resource.from_contents(schema)) for name, schema in schemas.items())
    validators = {}
    for name, schema in schemas.items():
        jsonschema.Draft202012Validator.check_schema(schema)
        validators[name] = jsonschema.Draft202012Validator(schema, registry=registry)
    fixture_dir = ROOT / "tests/fixtures/fact_graph"
    graph = json.loads((fixture_dir / "real_submission.graph.json").read_text(encoding="utf-8"))
    examples = json.loads((fixture_dir / "interface_examples.json").read_text(encoding="utf-8"))
    validators["fact_graph_v1.schema.json"].validate(graph)
    validators["ai_reader_cpr_v2.schema.json"].validate(graph["internal_result"])
    for db_graph in examples["database_row_graphs"]:
        validators["fact_graph_v1.schema.json"].validate(db_graph)
    graph_schema = schemas["fact_graph_v1.schema.json"]
    assert set(graph_schema["$defs"]["edge"]["properties"]["predicate"]["enum"]) == PREDICATES
    assert set(graph_schema["$defs"]["node"]["properties"]["node_type"]["enum"]) == NODE_TYPES
    ref = examples["object_ref"]
    assert ref["build_id"] == graph["build_id"] and ref["scope_key"] == graph["scope_key"]
    assert ref["id"] in {node["node_id"] for node in graph["nodes"]}
