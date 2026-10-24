"""Closed query contract, provenance isolation and real Workstream A integration."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.fact_graph.compiler import compile_reader_graph
from services.data_association.contracts import EvidenceWorkspace
from services.data_association.fixtures import mock_graphs
from services.data_association.graph_query import GraphQueryTool
from services.data_association.planner import PATH_TEMPLATE_REGISTRY, semantic_dedup_key
from services.data_association.providers import MockGraphProvider, PublishedGraphProvider


def query(template="entry_to_variants_v1", anchor_type="document", anchor_id="document:1",
          target="evidence_variant", **updates):
    return dict(intent_id="qi:test", run_id="run:test", path_template_id=template,
                anchor_refs=[dict(object_type=anchor_type, object_id=anchor_id)],
                target_type=target, **updates)


def ids(result):
    return {unit.subject_ref.object_id for unit in result.evidence_units}


@pytest.mark.parametrize("template,kind,anchor,target,expected", [
    ("entry_to_variants_v1", "document", "document:1", "evidence_variant", {"variant:1"}),
    ("entry_to_variants_v1", "paper_entry", "entry:1", "evidence_variant", {"variant:1"}),
    ("gene_to_variants_v1", "gene", "gene:1", "evidence_variant", {"variant:1", "variant:2"}),
    ("gene_to_variants_v1", "paper_entry", "entry:1", "evidence_variant", {"variant:1", "variant:2"}),
    ("gene_to_variants_v1", "database_record", "record:higs:1", "evidence_variant", {"variant:1", "variant:2"}),
    ("variant_to_context_v1", "evidence_variant", "variant:1", "condition", {"condition:1"}),
    ("variant_to_context_v1", "evidence_variant", "variant:1", "outcome", {"outcome:1"}),
    ("variant_to_sources_v1", "evidence_variant", "variant:1", "source", {"source:1"}),
    ("variant_to_sources_v1", "outcome", "outcome:1", "source", {"source:1"}),
    *[("variant_to_records_v1", kind, anchor, "database_record",
       {f"record:{table}:1" for table in ("sigs", "higs", "migs", "vigs", "others")})
      for kind, anchor in (("evidence_variant", "variant:1"), ("gene", "gene:1"), ("taxon", "taxon:1"))],
])
def test_all_registered_paths(template, kind, anchor, target, expected):
    result = GraphQueryTool(MockGraphProvider()).execute(query(template, kind, anchor, target))
    assert result.status == "ok"
    assert ids(result) == expected
    assert result.returned_count == result.total_count == len(expected)
    for unit in result.evidence_units:
        assert unit.matched_path_template == template and unit.why_matched
        assert unit.source_locators and unit.graph_node_ids and unit.graph_edge_ids
        assert {source["source_id"] for source in unit.source_details} == set(unit.source_locators)


def test_all_and_any_anchor_semantics():
    tool = GraphQueryTool(MockGraphProvider())
    intent = query()
    intent["anchor_refs"].append(dict(object_type="document", object_id="document:2"))
    assert tool.execute(intent).status == "empty"
    assert ids(tool.execute(dict(intent, anchor_operator="any"))) == {"variant:1", "variant:2"}
    intent["anchor_refs"][1] = dict(object_type="paper_entry", object_id="entry:1")
    assert ids(tool.execute(intent)) == {"variant:1"}
    assert PATH_TEMPLATE_REGISTRY["variant_to_context_v1"].anchor_operators == {"all"}
    assert PATH_TEMPLATE_REGISTRY["variant_to_sources_v1"].anchor_operators == {"all"}


@pytest.mark.parametrize("template,kind,anchor,target", [
    ("gene_to_variants_v1", "paper_entry", "entry:1", "evidence_variant"),
    ("variant_to_context_v1", "evidence_variant", "variant:1", "condition"),
    ("variant_to_sources_v1", "evidence_variant", "variant:1", "source"),
    ("variant_to_records_v1", "evidence_variant", "variant:1", "database_record"),
])
def test_multiple_anchors_in_remaining_templates(template, kind, anchor, target):
    tool = GraphQueryTool(MockGraphProvider())
    intent = query(template, kind, anchor, target)
    intent["anchor_refs"].append(dict(object_type=kind, object_id=anchor.replace(":1", ":2")))
    result = tool.execute(intent)
    if template in {"variant_to_context_v1", "variant_to_sources_v1"}:
        assert result.status == "empty"
    else:
        assert result.status == "ok"
        assert ids(result) == ids(tool.execute(dict(intent, anchor_operator="any")))


def test_outcome_source_query_only_returns_measurement_bound_locators():
    graphs = mock_graphs()
    other_source = dict(graphs[0]["sources"][0], source_id="source:other", logical_field="dosage")
    graphs[0]["sources"].append(other_source)
    graphs[0]["edges"].append(dict(edge_id="extra:source", subject_id="variant:1",
        predicate="VARIANT_SUPPORTED_BY", object_id="source:other", source_ids=["source:other"]))
    tool = GraphQueryTool(MockGraphProvider(graphs))
    assert ids(tool.execute(query("variant_to_sources_v1", "evidence_variant", "variant:1", "source"))) == {"source:1", "source:other"}
    assert ids(tool.execute(query("variant_to_sources_v1", "outcome", "outcome:1", "source"))) == {"source:1"}


@pytest.mark.parametrize("updates", [
    {"path_template_id": "SELECT * FROM secrets"}, {"path_template_id": "entry_to_variants_v2"},
    {"anchor_refs": [{"object_type": "gene", "object_id": "gene:1"}]},
    {"target_type": "source"}, {"anchor_operator": "xor"}, {"strategy": "custom"},
    {"limit": 0}, {"limit": 201}, {"limit": True}, {"limit": "20"}, {"offset": -1},
    {"scope": [{"field_concept": "Relative mRNA Level", "operator": "eq", "value": 1}]},
    {"scope": [{"field_concept": "rna_type", "operator": "contains", "value": "dsRNA"}]},
    {"scope": [{"field_concept": "rna_type", "operator": "in", "value": []}]},
    {"scope": [{"field_concept": "rna_type", "operator": "eq", "value": ["dsRNA"]}]},
    {"scope": [{"field_concept": "rna_type", "operator": "eq", "value": {"sql": "secret"}}]},
    {"scope": [{"field_concept": "dosage", "operator": "gt", "value": "nan"}]},
    {"scope": [{"field_concept": "dosage", "operator": "gt", "value": True}]},
    {"scope": [{"field_concept": "rna_type", "operator": "eq",
                "value_from_evidence": {"evidence_id": "ev:1", "path": "rna_type"}}]},
    {"sql": "SELECT secrets FROM private"},
])
def test_invalid_query_never_loads_provider_or_echoes_input(updates):
    provider = MockGraphProvider()
    result = GraphQueryTool(provider).execute(dict(query(), **updates))
    assert result.status == "unsupported_query" and provider.load_count == 0
    assert "secret" not in result.model_dump_json()


@pytest.mark.parametrize("template,target", [("variant_to_context_v1", "condition"), ("variant_to_sources_v1", "source")])
def test_any_is_rejected_when_template_does_not_allow_it(template, target):
    provider = MockGraphProvider()
    result = GraphQueryTool(provider).execute(query(template, "evidence_variant", "variant:1", target, anchor_operator="any"))
    assert result.status == "unsupported_query" and provider.load_count == 0


def test_reseed_step_and_workspace_revision():
    provider = MockGraphProvider()
    tool = GraphQueryTool(provider)
    workspace = EvidenceWorkspace(workspace_id="ws:test", run_id="run:test")
    first = tool.execute(query(), workspace=workspace)
    from services.data_association.contracts import EvidenceQueryIntent
    appended = workspace.append(first, EvidenceQueryIntent.model_validate(query()))
    assert workspace.revision == 0 and not workspace.evidence_unit_ids
    assert appended.revision == 1 and appended.evidence_unit_ids
    step = query("variant_to_context_v1", "evidence_variant", "variant:1", "outcome", strategy="step")
    assert tool.execute(step, workspace=appended).status == "ok"
    count = provider.load_count
    assert tool.execute(step).status == "unsupported_query"
    assert tool.execute(step, workspace=workspace).status == "unsupported_query"
    assert tool.execute(step, workspace=appended.model_copy(update={"run_id": "other"})).status == "unsupported_query"
    assert provider.load_count == count
    # Reseeding can start outside the existing workspace.
    assert tool.execute(query(anchor_id="document:2"), workspace=appended).status == "ok"


@pytest.mark.parametrize("operator,value,expected", [
    ("eq", " DSRNA ", {"variant:1", "variant:2"}), ("ne", "dsRNA", set()),
    ("in", [" siRNA ", "dsRNA"], {"variant:1", "variant:2"}),
    ("gt", 1, {"variant:2"}), ("gte", 2, {"variant:2"}),
    ("lt", 2, {"variant:1"}), ("lte", 1, {"variant:1"}),
])
def test_scope_filters(operator, value, expected):
    field = "dosage" if operator in {"gt", "gte", "lt", "lte"} else "rna_type"
    result = GraphQueryTool(MockGraphProvider()).execute(query("gene_to_variants_v1", "gene", "gene:1",
        scope=[dict(field_concept=field, operator=operator, value=value)]))
    assert ids(result) == expected


def test_missing_scope_fact_cannot_prove_inequality_and_exact_mode_preserves_case():
    tool = GraphQueryTool(MockGraphProvider())
    for field, value, mode in (("phenotypic_result", "none", "canonical"), ("rna_type", "DSRNA", "exact_set")):
        operator = "ne" if field == "phenotypic_result" else "eq"
        assert tool.execute(query(scope=[dict(field_concept=field, operator=operator, value=value, value_match_mode=mode)])).status == "empty"


def test_pagination_empty_and_out_of_range_are_distinct():
    tool = GraphQueryTool(MockGraphProvider())
    intent = query("gene_to_variants_v1", "gene", "gene:1", limit=1)
    first, second, beyond = [tool.execute(dict(intent, offset=offset)) for offset in (0, 1, 2)]
    assert first.total_count == second.total_count == beyond.total_count == 2
    assert first.has_more and first.truncated
    assert not second.has_more and second.truncated and ids(first).isdisjoint(ids(second))
    assert beyond.status == "empty" and beyond.page_status == "page_out_of_range" and beyond.truncated
    empty = GraphQueryTool(MockGraphProvider(scenario="empty")).execute(dict(intent, offset=2))
    assert empty.status == "empty" and empty.page_status == "empty" and not empty.truncated
    assert not empty.has_more and empty.total_count == 0


def test_semantic_dedup_normalizes_order_duplicates_and_canonical_values():
    first = query(scope=[dict(field_concept="rna_type", operator="in", value=[" dsRNA ", "siRNA"])])
    first["anchor_refs"].append(dict(object_type="paper_entry", object_id="entry:1"))
    second = deepcopy(first)
    second.update(intent_id="qi:other", run_id="run:other", requested_by="agent_2", goal="another phrasing")
    second["anchor_refs"] = list(reversed(second["anchor_refs"])) + second["anchor_refs"][:1]
    second["scope"] = [dict(field_concept="rna_type", operator="in", value=["SIRNA", "DSRNA", "DSRNA"], value_origin="user")]*2
    assert semantic_dedup_key(first) == semantic_dedup_key(second)
    assert semantic_dedup_key(first) != semantic_dedup_key(dict(first, offset=1))
    tool = GraphQueryTool(MockGraphProvider())
    result_a, result_b = tool.execute(first), tool.execute(second)
    assert result_a.query_id != result_b.query_id
    assert result_a.evidence_units[0].evidence_unit_id != result_b.evidence_units[0].evidence_unit_id
    assert tool.execute(first).query_id == result_a.query_id


def test_missing_sources_and_owner_failures_are_explicit_and_do_not_leak():
    missing_tool = GraphQueryTool(MockGraphProvider(scenario="source_missing"))
    missing = missing_tool.execute(query())
    assert missing.status == "ok" and missing.warnings == ("source_missing",)
    assert not missing.evidence_units[0].source_locators
    assert missing.evidence_units[0].validation_status == "needs_review"
    sources = missing_tool.execute(query("variant_to_sources_v1", "evidence_variant", "variant:1", "source"))
    assert sources.status == "empty" and sources.warnings == ("source_missing",)
    for provider in (MockGraphProvider(scenario="owner_mismatch"), MockGraphProvider(authorized_submission_ids=(2,))):
        result = GraphQueryTool(provider).execute(query())
        assert result.status == "failed" and result.error["code"] == "anchor_not_accessible"
        assert not result.evidence_units and not result.subgraph.node_ids
    failed = GraphQueryTool(MockGraphProvider(scenario="failed")).execute(query())
    assert failed.error["code"] == "provider_failed"


def test_record_evidence_does_not_borrow_anchor_variant_outcomes_or_sources():
    result = GraphQueryTool(MockGraphProvider()).execute(query("variant_to_records_v1", "evidence_variant", "variant:1", "database_record"))
    for unit in result.evidence_units:
        assert unit.variant_ref is None and not unit.outcome_atoms and not unit.condition_contexts
        assert "relative_mrna_level" not in unit.logical_record
        assert unit.source_locators == ("source:" + unit.subject_ref.object_id,)


def test_cross_paper_variant_provenance_belongs_to_target_paper():
    result = GraphQueryTool(MockGraphProvider()).execute(query("gene_to_variants_v1", "paper_entry", "entry:1"))
    for unit in result.evidence_units:
        suffix = unit.subject_ref.object_id.split(":")[-1]
        assert unit.source_locators == (f"source:{suffix}",)
        assert {source["submission_id"] for source in unit.source_details} == {int(suffix)}


def test_record_uses_its_own_projected_variant_even_when_anchor_differs():
    graphs = mock_graphs()
    graphs[1]["nodes"][2]["payload"]["logical_record"]["relative_mrna_level"] = 0.75
    next(node for node in graphs[1]["nodes"] if node["node_type"] == "outcome")["payload"]["value"] = 0.75
    graphs[2]["edges"].append(dict(edge_id="projection:own", subject_id="record:sigs:1",
        predicate="DB_RECORD_PROJECTS_VARIANT", object_id="variant:2", source_ids=[]))
    tool = GraphQueryTool(MockGraphProvider(graphs))
    result = tool.execute(query("variant_to_records_v1", "evidence_variant", "variant:1", "database_record"))
    unit = next(unit for unit in result.evidence_units if unit.subject_ref.object_id == "record:sigs:1")
    assert unit.variant_ref == "variant:2" and unit.outcome_atoms[0].raw_value == 0.75
    assert unit.condition_refs == ("condition:2",) and "source:1" not in unit.source_locators
    context = tool.execute(query("variant_to_context_v1", "database_record", "record:sigs:1", "outcome"))
    assert ids(context) == {"outcome:2"}


def test_shared_source_does_not_arbitrarily_select_variant_context():
    graphs = mock_graphs()
    graphs[1]["edges"].append(dict(edge_id="shared:source", subject_id="variant:2",
        predicate="VARIANT_SUPPORTED_BY", object_id="source:1", source_ids=["source:1"]))
    result = GraphQueryTool(MockGraphProvider(graphs)).execute(query("variant_to_sources_v1", "evidence_variant", "variant:1", "source"))
    unit = result.evidence_units[0]
    assert unit.variant_ref is None and not unit.outcome_atoms and not unit.condition_refs
    assert not unit.logical_record and unit.source_locators == ("source:1",)


def test_locator_scope_ownership_and_payload_allowlist():
    graphs = mock_graphs()
    graphs[0]["sources"][0]["private_connection"] = "credential-secret"
    graphs[0]["sources"][0]["submission_id"] = 999
    result = GraphQueryTool(MockGraphProvider(graphs)).execute(query())
    assert not result.evidence_units[0].source_details
    assert "source_missing" in result.warnings
    assert "credential-secret" not in result.model_dump_json()
    graphs[0]["sources"][0]["submission_id"] = 1
    result = GraphQueryTool(MockGraphProvider(graphs)).execute(query())
    assert result.evidence_units[0].source_details and "credential-secret" not in result.model_dump_json()


def test_read_only_query_surface_and_snapshot_isolation():
    graphs = mock_graphs()
    before = deepcopy(graphs)
    provider = MockGraphProvider(graphs)
    tool = GraphQueryTool(provider)
    tool.execute(query())
    assert graphs == before
    snapshot = provider.load()
    snapshot.nodes["variant:1"]["payload"]["logical_record"]["rna_type"] = "mutated"
    assert provider.load().nodes["variant:1"]["payload"]["logical_record"]["rna_type"] == "dsRNA"
    for cls in (GraphQueryTool, PublishedGraphProvider, MockGraphProvider):
        assert not any(hasattr(cls, method) for method in ("write", "insert", "update", "delete", "execute_sql", "execute_cypher"))


def test_query_actual_workstream_a_compiled_fixture():
    frozen = json.loads((ROOT / "tests/fixtures/fact_graph/real_submission.graph.json").read_text(encoding="utf-8"))
    compiled = compile_reader_graph(frozen["internal_result"], submission_id=frozen["submission_id"])
    provider = MockGraphProvider([compiled], authorized_submission_ids=[compiled["submission_id"]])
    tool = GraphQueryTool(provider)
    document = next(node["node_id"] for node in compiled["nodes"] if node["node_type"] == "document")
    result = tool.execute(query(anchor_id=document))
    expected = {node["node_id"] for node in compiled["nodes"] if node["node_type"] == "evidence_variant"}
    assert result.status == "ok" and ids(result) == expected
    assert any(unit.outcome_atoms for unit in result.evidence_units)
    for unit in result.evidence_units:
        assert unit.source_locators and unit.condition_contexts
        outcome_edges = [edge for edge in compiled["edges"] if edge["subject_id"] == unit.variant_ref and edge["predicate"] == "VARIANT_REPORTS_OUTCOME"]
        assert {atom.outcome_ref for atom in unit.outcome_atoms} == {edge["object_id"] for edge in outcome_edges}
        for atom in unit.outcome_atoms:
            assert atom.source_locators
            assert all(provider.load().sources[key]["logical_field"] == atom.field for key in atom.source_locators)
