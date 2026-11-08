"""Offline report contracts and evidence boundaries; no DB, model or executor.

Reusable assembler fixtures: make_snapshot(), make_row(), make_evidence(),
make_result(), make_report_draft(), and report_inputs. Deliberate model_copy
changes below simulate an untrusted boundary payload, never execution updates.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

import pytest
from pydantic import ValidationError

BACKEND = str(Path(__file__).resolve().parents[2] / "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from services.ai_assistant.contracts import (
    AnswerPacket,
    ComposerOutput,
    EvidenceItem,
    EvidenceLineage,
    FactAtom,
    JudgeOutput,
    SessionState,
    StageTimings,
    Task,
    TaskJudgement,
    WorkflowResult,
    validate_tool_facts,
)
from services.workbench.contracts import (
    InputSnapshot,
    PositiveReference,
    ReportDraft,
    ReportNetwork,
    WorkbenchToolFacts,
)
from services.workbench.evidence_index import accepted_packet, build_evidence_index
from services.workbench.materials import MaterialInput
from services.workbench.network import project_network


WORKBENCH_TOOLS = (
    "material_evidence_query", "table_summary",
)
STAMP = "2026-09-14T00:00:00Z"
QUESTION = "Compare the selected material with the reported experiment."


def make_snapshot(**overrides):
    """A saved, selected table in B's MaterialInput-compatible shape."""
    payload = {
        "workspace_id": "workspace-1", "report_id": "report-1", "revision": 3,
        "question": QUESTION, "created_at": STAMP,
        "materials": [{
            "id": "m1", "kind": "table", "title": "Original experiment table",
            "source": {
                "sheet": "Results", "columns": ["dose", "mortality"],
                "rows": [["10 mg/L", None]], "row_numbers": [17],
                "column_mapping": {
                    "dosage": {"column": "dose", "unit": "mg/L", "confirmed": True},
                },
            },
            "content_hash": "saved-material-hash",
            "normalized": {"sheet": "Results", "row_numbers": [17]},
        }],
        "requests": [{"id": "request-1", "material_id": "m1", "text": QUESTION}],
    }
    payload.update(overrides)
    return InputSnapshot.model_validate(payload)


def make_relation(**overrides):
    payload = {
        "source": {"object_type": "material", "object_id": "m1"},
        "target": {"object_type": "evidence_variant", "object_id": "variant-1"},
        "relation": "source table records this experimental treatment",
        "claim_type": "reported_result",
    }
    payload.update(overrides)
    return payload


def make_positive_basis(**overrides):
    payload = {
        "status": "literature_reported", "basis": "Reported treatment/control comparison",
        "endpoint": "mortality at 48 h", "result": "Higher than the matched control",
    }
    payload.update(overrides)
    return payload


def make_row(**overrides):
    """One experiment, retaining raw coordinates, missing cells and conditions."""
    payload = {
        "evidence_unit_id": "unit:case-1", "source_kind": "reader",
        "material_ids": ["m1"], "material_version": "reader-result-v2",
        "material_hashes": {"m1": "saved-material-hash"},
        "source_locators": [{
            "material_id": "m1", "sheet": "Results", "row": 17,
            "columns": [2, 5], "original_cells": ["10 mg/L", None],
        }],
        "source_details": [{"submission_id": 123, "entry_id": "entry-1", "page": 4}],
        "conditions": [{
            "dose": {"raw": "10 mg/L", "value": 10, "unit": "mg/L"},
            "time": {"value": 48, "unit": "h"}, "control": "matched vehicle",
        }],
        "limitations": ["Only this treatment and endpoint were assessed."],
        "parameters": {"extraction": {"pages": [4], "version": "reader-v2"}},
        "data": {"target_gene": "GeneA", "raw_cells": ["10 mg/L", None]},
        "subject_ref": {"object_type": "evidence_variant", "object_id": "variant-1"},
        "relations": [], "validation_status": "needs_review", "retrieved_at": STAMP,
    }
    payload.update(overrides)
    return payload


def make_facts(rows=None, **overrides):
    rows = [make_row()] if rows is None else list(rows)
    payload = {
        "rows": deepcopy(rows), "total_count": len(rows), "returned_count": len(rows),
        "offset": 0, "has_more": False, "warnings": [],
        "parameters": {"execution": {"version": "fixture-v1", "input_rows": [17]}},
    }
    payload.update(overrides)
    return payload


def make_evidence(rows=None, *, evidence_id="report-1:e1", task_id="task-1",
                  tool="material_evidence_query", source_params=None, **overrides):
    """Exercise registration, facts validation and EvidenceItem freezing."""
    if rows is None:
        source = "reader" if tool == "material_evidence_query" else "computation"
        rows = [make_row(source_kind=source)]
    facts = validate_tool_facts(tool, make_facts(rows))
    payload = {
        "id": evidence_id, "round": 1,
        "kind": "content_evidence" if facts["rows"] else "empty_evidence",
        "status": "ok" if facts["rows"] else "empty", "tool": tool,
        "summary": "Offline fixture evidence", "facts": facts,
        "source_params": source_params if source_params is not None else {
            "material_ids": ["m1"], "selection": {"rows": [17]}, "limit": 20, "offset": 0,
        },
        "lineage": EvidenceLineage(task_id=task_id, tool_call_id=f"call:{evidence_id}"),
    }
    payload.update(overrides)
    return EvidenceItem.model_validate(payload)


def make_task(task_id="task-1"):
    return Task(id=task_id, question=QUESTION, goal="Compare evidence with its conditions.")


def make_result(evidence=None, *, accepted_ids=None, tasks=None, judge=None,
                packet=None, report=None, **overrides):
    """Build a real WorkflowResult without constructing/running a workflow."""
    evidence = (make_evidence(),) if evidence is None else tuple(evidence)
    tasks = (make_task(),) if tasks is None else tuple(tasks)
    accepted_ids = {e.id for e in evidence} if accepted_ids is None else set(accepted_ids)
    if judge is None:
        judge = JudgeOutput(tasks=tuple(
            TaskJudgement(
                task_id=t.id, enough=True,
                accepted_evidence_ids=tuple(e.id for e in evidence
                                            if e.task_id == t.id and e.id in accepted_ids),
            ) for t in tasks
        ))
    payload = {
        "request_id": "report-1", "question": QUESTION, "terminal": "answer",
        "tasks": tasks, "compiled_tool_calls": (), "evidence": evidence, "judge": judge,
        "answer": ComposerOutput(
            answer="The reported result is conditional on the stated treatment.",
            confidence="low", report=report,
            claims=tuple({"claim": "Reported conditional result.", "evidence_ids": [e.id]}
                         for e in evidence if e.id in accepted_ids),
        ),
        "answer_packet": packet, "rounds": (), "timings": StageTimings(),
        "stop_reason": "fixture", "session_state": SessionState(session_id="report-1"),
    }
    payload.update(overrides)
    return WorkflowResult.model_validate(payload)


def make_report_draft(unit_id="unit:case-1", **overrides):
    """A semantic draft; the assembler must supply index, methods and graph."""
    payload = {
        "overview": {"scope_summary": QUESTION, "conclusions": []},
        "positive_references": [{
            "id": "case-1", "title": "Reported treatment", "evidence_unit_ids": [unit_id],
            "material_ids": ["m1"], "key_differences": ["One endpoint only"],
        }],
        "findings": [{
            "id": "finding-1", "statement": "The reported effect is conditional on treatment.",
            "claim_type": "reported_result", "domains": ["efficacy"],
            "material_ids": ["m1"], "request_ids": ["request-1"],
            "evidence_unit_ids": [unit_id], "conditions": ["Matched treatment and control"],
            "limitations": ["Does not establish cross-species efficacy."],
        }],
        "implications": [{
            "id": "implication-1", "statement": "Compare an additional matched treatment.",
            "finding_ids": ["finding-1"], "unresolved_question": "Does the effect transfer?",
            "suggested_method": "Matched-condition comparison",
            "discriminating_results": "Similar versus different treatment responses",
            "conditions": ["Preserve dose, time and endpoint"],
        }],
    }
    payload.update(overrides)
    return ReportDraft.model_validate(payload)


def packet_for(*evidence):
    return accepted_packet(make_result(evidence or None))


def test_same_record_projection_merges_complementary_fields():
    first = make_evidence([make_row(data={'target_gene': 'GeneA'})])
    second = make_evidence([make_row(data={'target_pest': 'Species A'},
        limitations=['Requested field not present: dosage'])], evidence_id='report-1:e2')
    index = build_evidence_index(packet_for(first, second), make_snapshot())
    entry = index['unit:case-1']
    assert entry.content['data'] == {'target_gene': 'GeneA', 'target_pest': 'Species A'}
    assert entry.evidence_ids == ('report-1:e1', 'report-1:e2')
    assert 'Requested field not present: dosage' in entry.limitations


def test_same_record_projection_rejects_changed_experimental_value():
    first = make_evidence([make_row(data={'target_gene': 'GeneA'})])
    second = make_evidence([make_row(data={'target_gene': 'GeneB'})], evidence_id='report-1:e2')
    with pytest.raises(ValueError, match='conflicting content'):
        build_evidence_index(packet_for(first, second), make_snapshot())


def row_atoms(packet):
    return tuple(atom for atom in packet.facts if not atom.metadata.get("scope_only") and not atom.metadata.get("projection_only"))


@pytest.fixture
def report_inputs():
    snapshot = make_snapshot()
    draft = make_report_draft()
    evidence = make_evidence([make_row(
        positive_basis=make_positive_basis(), relations=[make_relation()],
    )])
    result = make_result([evidence], report=draft)
    packet = accepted_packet(result)
    result = result.model_copy(update={"answer_packet": packet})
    return {"snapshot": snapshot, "draft": draft, "result": result, "packet": packet,
            "index": build_evidence_index(packet, snapshot)}


def test_snapshot_material_round_trips_through_existing_b_input_shape():
    material = make_snapshot().materials[0]
    parsed = MaterialInput.model_validate(material.model_dump(mode="json"))
    assert parsed.id == material.id and parsed.source == material.source
    assert parsed.content_hash == material.content_hash
    assert parsed.normalized == material.normalized


@pytest.mark.parametrize("violation", ["duplicate_material", "duplicate_request", "foreign_request"])
def test_snapshot_rejects_duplicate_or_unselected_input_references(violation):
    payload = make_snapshot().model_dump(mode="json")
    if violation == "duplicate_material":
        payload["materials"] *= 2
    elif violation == "duplicate_request":
        payload["requests"] *= 2
    else:
        payload["requests"][0]["material_id"] = "unselected"
    with pytest.raises(ValidationError):
        InputSnapshot.model_validate(payload)


@pytest.mark.parametrize("tool", WORKBENCH_TOOLS)
def test_workbench_facts_are_registered_without_an_arbitrary_row_cap(tool):
    rows = [make_row(evidence_unit_id=f"unit:{i}") for i in range(200)]
    facts = validate_tool_facts(tool, make_facts(rows))
    assert WorkbenchToolFacts.model_validate(facts).returned_count == 200
    rows.append(make_row(evidence_unit_id="unit:overflow"))
    expanded = validate_tool_facts(tool, make_facts(rows))
    assert expanded["returned_count"] == 201


@pytest.mark.parametrize("tool", WORKBENCH_TOOLS)
@pytest.mark.parametrize("violation", [
    "count_mismatch", "page_overflow", "has_more", "duplicate_unit", "unknown_field",
])
def test_facts_page_metadata_is_normalized_and_schema_errors_still_fail(tool, violation):
    facts = make_facts()
    if violation == "count_mismatch":
        facts["returned_count"] = 0
    elif violation == "page_overflow":
        facts["total_count"] = 0
    elif violation == "has_more":
        facts["has_more"] = True
    elif violation == "duplicate_unit":
        facts = make_facts([make_row(), make_row()])
    else:
        facts["rows"][0]["invented_confirmation"] = True
    if violation == "unknown_field":
        with pytest.raises(ValidationError):
            validate_tool_facts(tool, facts)
        return
    normalized = validate_tool_facts(tool, facts)
    assert normalized["returned_count"] == len(normalized["rows"])
    assert normalized["total_count"] >= normalized["offset"] + len(normalized["rows"])
    assert normalized["has_more"] == (
        normalized["offset"] + len(normalized["rows"]) < normalized["total_count"]
    )


@pytest.mark.parametrize("tool", WORKBENCH_TOOLS)
@pytest.mark.parametrize("restored", [False, True], ids=["executed", "json-restored"])
def test_execution_facts_and_parameters_are_deeply_frozen(tool, restored):
    item = make_evidence(tool=tool)
    if restored:
        item = EvidenceItem.model_validate_json(item.model_dump_json())
    before = item.model_dump_json()
    with pytest.raises(TypeError):
        item.facts["rows"].append({})
    with pytest.raises(TypeError):
        item.facts["rows"][0]["data"]["raw_cells"][1] = 0
    with pytest.raises(TypeError):
        item.facts["rows"][0]["conditions"][0]["dose"]["unit"] = "g/L"
    with pytest.raises(TypeError):
        item.facts["rows"][0]["parameters"]["extraction"]["pages"].append(9)
    with pytest.raises(TypeError):
        item.facts["parameters"]["execution"]["version"] = "rewritten"
    with pytest.raises(TypeError):
        item.source_params["selection"]["rows"].append(99)
    assert item.model_dump_json() == before


@pytest.mark.parametrize("tool", WORKBENCH_TOOLS)
def test_evidence_item_revalidates_success_facts_at_construction(tool):
    item = make_evidence(tool=tool, facts=make_facts(returned_count=0))
    assert item.facts["returned_count"] == len(item.facts["rows"])


def test_packet_fact_value_and_provenance_are_deeply_frozen():
    packet = packet_for()
    atom = row_atoms(packet)[0]
    before = packet.model_dump_json()
    with pytest.raises(TypeError):
        atom.value["data"]["raw_cells"].append("invented")
    with pytest.raises(TypeError):
        atom.metadata["parameters"]["selection"]["rows"][0] = 999
    with pytest.raises(TypeError):
        atom.metadata["source_locators"][0]["columns"].clear()
    assert packet.model_dump_json() == before


def test_accepted_packet_excludes_candidate_rejected_and_binding_evidence():
    good = make_evidence()
    candidate = make_evidence(evidence_id="candidate")
    binding = make_evidence(evidence_id="binding", evidence_role="binding_evidence")
    rejected = make_evidence(evidence_id="rejected")
    judge = JudgeOutput(tasks=(TaskJudgement(
        task_id="task-1", enough=False, accepted_evidence_ids=(good.id,),
        rejected_evidence=({"evidence_id": rejected.id, "reason_code": "too_weak"},),
    ),))
    result = make_result([good, candidate, binding, rejected], judge=judge)
    packet = accepted_packet(result)
    assert {(u.evidence_id, u.role, u.disposition) for u in packet.uses} == {
        (good.id, "answer", "accepted"),
    }
    assert {atom.evidence_id for atom in packet.facts} == {good.id}


@pytest.mark.parametrize("violation", [
    "duplicate_execution", "duplicate_task", "duplicate_judgement", "unknown_task",
    "unknown_evidence", "cross_task", "binding", "failed",
])
def test_accepted_packet_rejects_invalid_judge_and_execution_identity(violation):
    item = make_evidence()
    result = make_result([item])
    if violation == "duplicate_execution":
        result = result.model_copy(update={"evidence": (item, item)})
    elif violation == "duplicate_task":
        result = result.model_copy(update={"tasks": result.tasks * 2})
    elif violation == "duplicate_judgement":
        result = result.model_copy(update={"judge": JudgeOutput(tasks=result.judge.tasks * 2)})
    elif violation in {"unknown_task", "unknown_evidence", "cross_task"}:
        task_id = "other-task" if violation in {"unknown_task", "cross_task"} else "task-1"
        evidence_id = "missing" if violation == "unknown_evidence" else item.id
        judge = JudgeOutput(tasks=(TaskJudgement(
            task_id=task_id, enough=True, accepted_evidence_ids=(evidence_id,),
        ),))
        tasks = (*result.tasks, make_task("other-task")) if violation == "cross_task" else result.tasks
        result = result.model_copy(update={"judge": judge, "tasks": tasks})
    else:
        overrides = {"evidence_role": "binding_evidence"} if violation == "binding" else {
            "kind": "tool_error_evidence", "status": "failed", "evidence_role": "rejected_evidence",
        }
        result = make_result([make_evidence(**overrides)])
    with pytest.raises(ValueError):
        accepted_packet(result)


def test_packet_reconciliation_accepts_collection_reordering():
    evidence = (make_evidence(), make_evidence(evidence_id="report-1:e2", task_id="task-2"))
    result = make_result(evidence, tasks=(make_task(), make_task("task-2")))
    packet = accepted_packet(result)
    shuffled = packet.model_copy(update={
        "facts": packet.facts[::-1], "uses": packet.uses[::-1], "tasks": packet.tasks[::-1],
    })
    rebuilt = accepted_packet(result.model_copy(update={"answer_packet": shuffled}))
    assert rebuilt.model_dump(mode="json") == packet.model_dump(mode="json")


@pytest.mark.parametrize("violation", ["value", "metadata", "uses", "question", "duplicate_atom"])
def test_packet_reconciliation_rejects_content_or_provenance_tampering(violation):
    result = make_result()
    packet = accepted_packet(result)
    payload = packet.model_dump(mode="json")
    if violation == "value":
        payload["facts"][0]["value"]["data"]["target_gene"] = "InventedGene"
    elif violation == "metadata":
        payload["facts"][0]["metadata"]["source_kind"] = "computation"
    elif violation == "uses":
        payload["uses"][0]["disposition"] = "candidate"
    elif violation == "question":
        payload["question"] = "A different input scope"
    else:
        payload["facts"].append(deepcopy(payload["facts"][0]))
    supplied = AnswerPacket.model_validate(payload)
    with pytest.raises(ValueError, match="answer_packet differs"):
        accepted_packet(result.model_copy(update={"answer_packet": supplied}))


def test_empty_accepted_results_have_no_experimental_units_or_edges():
    snapshot = make_snapshot()
    packet = packet_for(make_evidence([]))
    assert packet.facts and all(a.metadata["scope_only"] for a in packet.facts)
    index = build_evidence_index(packet, snapshot)
    assert index == {}
    graph = project_network(snapshot, index)
    assert not graph.edges
    assert all(n.kind == "input" and not n.evidence_unit_ids for n in graph.nodes)
    assert not accepted_packet(make_result(evidence=(), accepted_ids=())).facts


def test_index_preserves_raw_coordinates_conditions_and_all_parameter_layers(report_inputs):
    entry = report_inputs["index"]["unit:case-1"]
    row = make_row()
    assert list(entry.source_locators) == row["source_locators"]
    assert list(entry.source_details) == row["source_details"]
    assert list(entry.conditions) == row["conditions"]
    assert entry.content["data"]["raw_cells"] == ["10 mg/L", None]
    assert entry.content["material_version"] == "reader-result-v2"
    assert entry.parameters["selection"] == {"rows": [17]}
    assert entry.parameters["execution"]["version"] == "fixture-v1"
    assert entry.parameters["extraction"]["pages"] == [4]
    assert entry.executions[0]["retrieved_at"] == STAMP
    assert entry.positive_basis.status == "literature_reported"
    assert entry.positive_basis.confirmation_source == ""


@pytest.mark.parametrize("violation", ["duplicate_atom", "unaccepted", "cross_task", "missing_unit", "foreign_material"])
def test_index_rejects_invalid_atom_identity_acceptance_or_selection(violation):
    packet = packet_for()
    atom = row_atoms(packet)[0]
    payload = atom.model_dump(mode="json")
    if violation == "duplicate_atom":
        altered = packet.model_copy(update={"facts": (atom, atom)})
    else:
        if violation == "unaccepted":
            payload["evidence_id"] = "unaccepted"
        elif violation == "cross_task":
            payload["task_id"] = "other-task"
        elif violation == "missing_unit":
            payload["metadata"].pop("evidence_unit_id")
        else:
            payload["metadata"]["material_ids"] = ["unselected"]
        altered = packet.model_copy(update={"facts": (FactAtom.model_validate(payload),)})
    with pytest.raises(ValueError):
        build_evidence_index(altered, make_snapshot())


def test_generated_unit_ids_do_not_depend_on_row_order_execution_id_or_page_position():
    rows = [make_row(evidence_unit_id="", subject_ref={
        "object_type": "evidence_variant", "object_id": f"variant-{i}",
    }, data={"target_gene": f"Gene{i}"}) for i in (1, 2)]
    first = packet_for(make_evidence(rows, source_params={"offset": 0, "limit": 20}))
    second = packet_for(make_evidence(rows[::-1], evidence_id="report-1:e2",
                                     source_params={"offset": 20, "limit": 50}))

    def identities(packet):
        index = build_evidence_index(packet, make_snapshot())
        return {entry.subject_ref.object_id: uid for uid, entry in index.items()}

    assert identities(first) == identities(second)
    assert len(set(identities(first).values())) == 2
    assert all(identities(first).values())


def test_repeated_unit_merges_execution_provenance_without_merging_experiments():
    first = make_evidence(source_params={"offset": 0, "limit": 20})
    second = make_evidence(evidence_id="report-1:e2", source_params={"offset": 20, "limit": 20})
    index = build_evidence_index(packet_for(first, second), make_snapshot())
    assert set(index) == {"unit:case-1"}
    entry = index["unit:case-1"]
    assert set(entry.evidence_ids) == {first.id, second.id}
    assert len(entry.fact_atom_ids) == 2
    assert {e["parameters"]["offset"] for e in entry.executions} == {0, 20}
    assert entry.content["data"]["target_gene"] == "GeneA"


@pytest.mark.parametrize("changed_field", ["data", "conditions", "source_locators"])
def test_same_unit_id_with_conflicting_scientific_content_is_rejected(changed_field):
    row = make_row()
    changes = {
        "data": {"target_gene": "DifferentGene"},
        "conditions": [{"dose": {"value": 100, "unit": "mg/L"}}],
        "source_locators": [{"sheet": "Results", "row": 999}],
    }
    row[changed_field] = changes[changed_field]
    packet = packet_for(make_evidence(), make_evidence([row], evidence_id="report-1:e2"))
    with pytest.raises(ValueError, match="conflicting content"):
        build_evidence_index(packet, make_snapshot())


@pytest.mark.parametrize("source_kind", ["user_material", "reader", "database"])
def test_computed_relation_requires_computation_source_at_facts_boundary(source_kind):
    row = make_row(source_kind=source_kind, relations=[make_relation(claim_type="computed_relation")])
    with pytest.raises(ValidationError, match="computation provenance"):
        validate_tool_facts("table_summary", make_facts([row]))


@pytest.mark.parametrize("source_kind", ["user_material", "computation"])
def test_user_input_or_computation_cannot_become_reported_experiment_or_positive(source_kind):
    with pytest.raises(ValidationError, match="experimental positive"):
        validate_tool_facts("material_evidence_query", make_facts([
            make_row(source_kind=source_kind, positive_basis=make_positive_basis()),
        ]))
    with pytest.raises(ValidationError, match="experimental relation"):
        validate_tool_facts("material_evidence_query", make_facts([
            make_row(source_kind=source_kind, relations=[make_relation()]),
        ]))


def test_confirmed_positive_requires_a_confirmation_source():
    with pytest.raises(ValidationError, match="confirmation source"):
        validate_tool_facts("material_evidence_query", make_facts([
            make_row(positive_basis=make_positive_basis(status="confirmed")),
        ]))


def test_validated_structure_does_not_automatically_establish_a_positive_case():
    snapshot = make_snapshot()
    packet = packet_for(make_evidence([make_row(validation_status="validated")]))
    index = build_evidence_index(packet, snapshot)
    entry = index["unit:case-1"]
    assert entry.validation_status == "validated" and entry.positive_basis is None
    graph = project_network(snapshot, index, cases=())
    assert not any(n.kind == "positive_case" for n in graph.nodes)


def test_graph_uses_only_explicit_relations_and_preserves_case_evidence(report_inputs):
    snapshot, index = report_inputs["snapshot"], report_inputs["index"]
    before = {uid: entry.model_dump(mode="json") for uid, entry in index.items()}
    cases = report_inputs["draft"].positive_references
    graph = project_network(snapshot, index, cases=cases)
    assert len(graph.edges) == 1
    edge = graph.edges[0]
    assert edge.claim_type == "reported_result" and edge.source_kind == "reader"
    assert edge.evidence_unit_ids == ("unit:case-1",)
    assert edge.parameters == index["unit:case-1"].parameters
    assert {edge.source, edge.target}.issubset({n.id for n in graph.nodes})
    assert any(n.kind == "positive_case" and n.evidence_unit_ids == ("unit:case-1",)
               for n in graph.nodes)
    assert graph.layout_semantics == "display_only"
    assert {uid: entry.model_dump(mode="json") for uid, entry in index.items()} == before


def test_textual_relationships_and_shared_conditions_never_create_edges():
    rows = [make_row(
        evidence_unit_id=f"unit:{i}",
        subject_ref={"object_type": "evidence_variant", "object_id": f"variant-{i}"},
        data={"statement": "GeneA targets the same pest and is related to the input."},
    ) for i in (1, 2)]
    snapshot = make_snapshot()
    index = build_evidence_index(packet_for(make_evidence(rows)), snapshot)
    graph = project_network(snapshot, index)
    assert len(graph.nodes) == 3 and not graph.edges


@pytest.mark.parametrize("endpoint", ["source", "target"])
def test_graph_drops_only_explicit_relations_with_unknown_endpoints(endpoint):
    relation = make_relation(**{endpoint: {"object_type": "gene", "object_id": "unseen-gene"}})
    snapshot = make_snapshot()
    index = build_evidence_index(packet_for(make_evidence([make_row(relations=[relation])])), snapshot)
    graph = project_network(snapshot, index)
    assert graph.edges == ()


@pytest.mark.parametrize("violation", ["foreign_material", "foreign_subject", "computed_source", "reported_source"])
def test_graph_independently_checks_material_and_relation_provenance(report_inputs, violation):
    index = dict(report_inputs["index"])
    entry = index["unit:case-1"]
    payload = entry.model_dump(mode="json")
    if violation == "foreign_material":
        payload["material_ids"] = ["unselected"]
    elif violation == "foreign_subject":
        payload["subject_ref"] = {"object_type": "material", "object_id": "unselected"}
    elif violation == "computed_source":
        payload["relations"][0]["claim_type"] = "computed_relation"
    else:
        payload["source_kind"] = "user_material"
    index["unit:case-1"] = type(entry).model_validate(payload)
    if violation in {"foreign_material", "foreign_subject"}:
        with pytest.raises(ValueError):
            project_network(report_inputs["snapshot"], index)
    else:
        graph = project_network(report_inputs["snapshot"], index)
        assert graph.edges == ()


def test_a_named_relation_endpoint_becomes_a_labeled_node():
    snapshot = make_snapshot()
    labeled = {
        "source": {"object_type": "database_record", "object_id": "record:sigs:7"},
        "target": {"object_type": "gene", "object_id": "gene:ncbi:GeneA:taxon:ncbi_taxonomy:10090"},
        "relation": "RECORD_HAS_GENE", "claim_type": "reported_result",
        "source_label": "sigs · 7", "target_label": "gene · ncbi:GeneA",
    }
    unnamed = {
        "source": {"object_type": "database_record", "object_id": "record:sigs:7"},
        "target": {"object_type": "taxon", "object_id": "taxon:ncbi_taxonomy:10090"},
        "relation": "RECORD_HAS_TAXON", "claim_type": "reported_result",
    }
    row = make_row(source_kind="database",
                   subject_ref={"object_type": "database_record", "object_id": "record:sigs:7"},
                   relations=[labeled, unnamed])
    index = build_evidence_index(packet_for(make_evidence([row])), snapshot)
    graph = project_network(snapshot, index)
    labels = {node.id: node.label for node in graph.nodes}
    assert labels["node:gene:gene:ncbi:GeneA:taxon:ncbi_taxonomy:10090"] == "gene · ncbi:GeneA"
    assert "node:taxon:taxon:ncbi_taxonomy:10090" not in labels
    assert [edge.relation for edge in graph.edges] == ["RECORD_HAS_GENE"]
    gene = next(node for node in graph.nodes if node.object_ref.object_type == "gene")
    assert gene.kind == "object" and gene.evidence_unit_ids == ("unit:case-1",)


def test_edge_identity_ignores_endpoint_labels():
    snapshot = make_snapshot()

    def graph_for(relation):
        row = make_row(source_kind="database", relations=[relation])
        return project_network(snapshot, build_evidence_index(packet_for(make_evidence([row])), snapshot))

    first = graph_for(make_relation(source_label="a name", target_label="another name"))
    second = graph_for(make_relation(source_label="", target_label=""))
    assert first.edges[0].id == second.edges[0].id


def test_one_relation_asserted_twice_becomes_one_edge():
    snapshot = make_snapshot()
    index = build_evidence_index(packet_for(
        make_evidence([make_row(evidence_unit_id="unit:a", relations=[make_relation()])]),
        make_evidence([make_row(evidence_unit_id="unit:b", relations=[make_relation()])],
                      evidence_id="report-1:e2"),
    ), snapshot)
    graph = project_network(snapshot, index)
    assert len(graph.edges) == 1
    edge = graph.edges[0]
    assert set(edge.evidence_unit_ids) == {"unit:a", "unit:b"}
    assert edge.source_kinds == ("reader",) and edge.source_kind == "reader"
    # One unit's execution parameters cannot describe a merged edge.
    assert edge.parameters == {}


def test_edge_identity_ignores_which_units_support_it():
    snapshot = make_snapshot()
    single = build_evidence_index(packet_for(
        make_evidence([make_row(relations=[make_relation()])])), snapshot)
    merged = build_evidence_index(packet_for(
        make_evidence([make_row(relations=[make_relation()])]),
        make_evidence([make_row(evidence_unit_id="unit:b", relations=[make_relation()])],
                      evidence_id="report-1:e2"),
    ), snapshot)
    assert project_network(snapshot, single).edges[0].id == project_network(snapshot, merged).edges[0].id


def test_single_unit_edge_keeps_its_parameters():
    snapshot = make_snapshot()
    index = build_evidence_index(packet_for(
        make_evidence([make_row(relations=[make_relation()])])), snapshot)
    edge = project_network(snapshot, index).edges[0]
    assert edge.parameters["extraction"]["version"] == "reader-v2"


def test_same_predicate_with_different_objects_stays_two_edges():
    snapshot = make_snapshot()
    row = make_row(relations=[
        make_relation(target={"object_type": "gene", "object_id": "GeneA"},
                      source_label="m1", target_label="GeneA"),
        make_relation(target={"object_type": "gene", "object_id": "GeneB"},
                      source_label="m1", target_label="GeneB"),
    ])
    index = build_evidence_index(packet_for(make_evidence([row])), snapshot)
    graph = project_network(snapshot, index)
    assert len(graph.edges) == 2
    assert {edge.target for edge in graph.edges} == {"node:gene:GeneA", "node:gene:GeneB"}


def test_reader_relation_endpoint_is_the_same_node_as_its_subject():
    snapshot = make_snapshot()
    row = make_row(
        source_kind="reader",
        subject_ref={"object_type": "evidence_variant", "object_id": "variant:6:variant-1"},
        relations=[{
            "source": {"object_type": "evidence_variant", "object_id": "variant:6:variant-1"},
            "target": {"object_type": "gene", "object_id": "gene:ncbi:1234:taxon:ncbi_taxonomy:10090"},
            "relation": "VARIANT_TARGETS_GENE", "claim_type": "reported_result",
            "source_label": "variant · entry-1", "target_label": "gene · ncbi:1234",
        }],
    )
    index = build_evidence_index(packet_for(make_evidence([row])), snapshot)
    graph = project_network(snapshot, index)
    variants = [node for node in graph.nodes if node.object_ref.object_type == "evidence_variant"]
    assert len(variants) == 1
    # The tool's name replaces the placeholder; the node stays one object.
    assert variants[0].label == "variant · entry-1"
    assert graph.edges[0].source == variants[0].id
    assert graph.edges[0].target == "node:gene:gene:ncbi:1234:taxon:ncbi_taxonomy:10090"


def test_bounded_graph_keeps_the_node_with_more_supporting_units():
    snapshot = make_snapshot()
    def row(unit, subject):
        return make_row(evidence_unit_id=unit,
                        subject_ref={"object_type": "evidence_variant", "object_id": subject})
    index = build_evidence_index(packet_for(
        make_evidence([row("unit:a", "variant-a")]),
        make_evidence([row("unit:b", "variant-a")], evidence_id="report-1:e2"),
        make_evidence([row("unit:c", "variant-b")], evidence_id="report-1:e3"),
    ), snapshot)
    graph = project_network(snapshot, index, max_nodes=2)
    assert [node.object_ref.object_id for node in graph.nodes] == ["m1", "variant-a"]


@pytest.mark.parametrize("label", ["related", "associated", "相关", "关联"])
def test_graph_preserves_unspecified_relation_labels_without_blocking_report(label):
    snapshot = make_snapshot()
    index = build_evidence_index(packet_for(make_evidence([
        make_row(relations=[make_relation(relation=label)]),
    ])), snapshot)
    graph = project_network(snapshot, index)
    assert graph.edges[0].relation == label


def test_computed_graph_preserves_algorithm_and_does_not_become_experimental():
    snapshot = make_snapshot()
    row = make_row(
        source_kind="computation", positive_basis=None,
        relations=[make_relation(claim_type="computed_relation", relation="sequence similarity in this interval")],
        parameters={"algorithm": "Smith-Waterman", "orientation": "forward",
                    "alignment": {"query_interval": [1, 20], "target_interval": [5, 24]}},
        data={"identity": 0.9, "identity_denominator": 20},
    )
    index = build_evidence_index(packet_for(make_evidence([row], tool="table_summary")), snapshot)
    graph = project_network(snapshot, index)
    assert len(graph.edges) == 1
    edge = graph.edges[0]
    assert (edge.claim_type, edge.source_kind) == ("computed_relation", "computation")
    assert edge.parameters["algorithm"] == "Smith-Waterman"
    assert edge.parameters["alignment"]["query_interval"] == [1, 20]
    assert not any(n.kind == "positive_case" for n in graph.nodes)


@pytest.mark.parametrize("source_kind", ["reader", "computation", "user_material"])
def test_hypothesis_keeps_its_type_and_is_never_promoted_to_experimental_result(source_kind):
    snapshot = make_snapshot()
    row = make_row(source_kind=source_kind, relations=[make_relation(
        claim_type="hypothesis", relation="may transfer under matched conditions; untested",
    )])
    index = build_evidence_index(packet_for(make_evidence([row])), snapshot)
    graph = project_network(snapshot, index)
    assert len(graph.edges) == 1
    assert graph.edges[0].claim_type == "hypothesis"
    assert graph.edges[0].source_kind == source_kind
    assert graph.edges[0].evidence_unit_ids == ("unit:case-1",)
    assert index["unit:case-1"].positive_basis is None
    assert not any(n.kind == "positive_case" for n in graph.nodes)


def test_bounded_graph_never_leaves_dangling_edges_or_discards_index(report_inputs):
    index = report_inputs["index"]
    before = {uid: entry.model_dump(mode="json") for uid, entry in index.items()}
    graph = project_network(report_inputs["snapshot"], index, max_nodes=1, max_edges=1)
    assert graph.truncated and graph.total_nodes == 2 and graph.total_edges == 1
    assert len(graph.nodes) == 1 and graph.nodes[0].is_anchor
    assert not graph.edges
    assert {uid: entry.model_dump(mode="json") for uid, entry in index.items()} == before


@pytest.mark.parametrize("violation", ["duplicate_node", "duplicate_edge", "dangling_edge"])
def test_network_schema_rejects_duplicate_ids_and_dangling_edges(report_inputs, violation):
    graph = project_network(report_inputs["snapshot"], report_inputs["index"])
    payload = graph.model_dump(mode="json")
    if violation == "duplicate_node":
        payload["nodes"].append(deepcopy(payload["nodes"][0]))
    elif violation == "duplicate_edge":
        payload["edges"].append(deepcopy(payload["edges"][0]))
    else:
        payload["edges"][0]["target"] = "missing-node"
    with pytest.raises(ValidationError):
        ReportNetwork.model_validate(payload)


@pytest.mark.parametrize("server_field", ["network", "evidence_index", "methods_and_limits"])
def test_report_draft_cannot_supply_server_owned_artifacts(server_field):
    with pytest.raises(ValidationError):
        make_report_draft(**{server_field: {}})


def test_case_schema_accepts_multiple_experimental_units_for_assembler_cleanup():
    case = PositiveReference(id="mixed-case", title="Different treatments merged",
                             evidence_unit_ids=("unit:treatment-a", "unit:treatment-b"))
    assert len(case.evidence_unit_ids) == 2


def test_same_unit_with_new_retrieval_timestamp_keeps_each_execution():
    first = make_evidence()
    second = make_evidence([make_row(retrieved_at="2026-09-14T01:00:00Z")], evidence_id="later")
    entry = build_evidence_index(packet_for(first, second), make_snapshot())["unit:case-1"]
    assert len(entry.executions) == 2
    assert {e["retrieved_at"] for e in entry.executions} == {STAMP, "2026-09-14T01:00:00Z"}


def test_locator_cannot_reference_material_outside_declared_input():
    row = make_row(source_locators=[{"material_id": "unselected", "row": 17}])
    with pytest.raises(ValueError, match="source locator"):
        build_evidence_index(packet_for(make_evidence([row])), make_snapshot())
