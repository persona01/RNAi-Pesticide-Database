from __future__ import annotations

import sys
import threading
import time
import unittest
import json
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.v16.catalog import V16EvidenceCatalog  # noqa: E402
from services.v16.claim_validator import validate_composed_answer  # noqa: E402
from services.v16.composer import Composer  # noqa: E402
from services.v16.compiler import ToolCallCompiler  # noqa: E402
from services.v16.contracts import (  # noqa: E402
    Clarification, ComposerOutput, CountByFieldValueParams, EvidenceCoverage, EvidenceItem, EvidenceLineage,
    JudgeOutput, PairParams, PlannerOutput, SessionState, SingleFieldParams, StageContractError, Task, ToolCall,
    ToolIntent, UserConstraints,
)
from services.v16.db_tools import DatabaseTools  # noqa: E402
from services.v16.derive import derive_evidence_bundle  # noqa: E402
from services.v16.effect_numeric import parse_effect  # noqa: E402
from services.v16.evidence_projection import composer_evidence_summary, judge_facts  # noqa: E402
from services.v16.executor import V16ToolExecutor  # noqa: E402
from services.v16.gate import V16Gate  # noqa: E402
from services.v16.judge import Judge  # noqa: E402
from services.v16.planner import Planner, PlannerOutputShapeGuard  # noqa: E402
from services.v16.router import V16Router  # noqa: E402
from services.v16.session import SessionStore  # noqa: E402
from services.v16.tool_specs import TOOL_SPEC_REGISTRY, assert_tool_spec_coverage  # noqa: E402
from services.v16.workflow import EvidenceWorkflowV16, V16WorkflowError, materialize_evidence_values  # noqa: E402


def physical_columns():
    return {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }


def catalog():
    return V16EvidenceCatalog(table_columns=physical_columns(), strict_registry=False)


def evidence(eid="req:e1", task="q1", facts=None):
    return EvidenceItem(
        id=eid, round=1, kind="content_evidence", status="ok", tool="count_records",
        source_params={"table_group": "all_rnai_tables", "scope": [], "limit": 20},
        summary="count", facts=facts or {"total": 3},
        coverage=EvidenceCoverage(executed_tables=("sigs",)),
        lineage=EvidenceLineage(task_id=task, tool_call_id="t1"),
    )


class FakeExecutor:
    gate_rejection = staticmethod(V16ToolExecutor.gate_rejection)

    def execute(self, call, *, round_number, evidence_id):
        return evidence(evidence_id, call.task_id)


class ScriptedLlm:
    def __init__(self, planner, judge, composer):
        self.outputs = {"planner": list(planner), "judge": list(judge), "composer": list(composer)}

    def __call__(self, purpose, messages):
        return self.outputs[purpose].pop(0)


def plan(tool="count_records", params=None, tasks=None):
    return {
        "tasks": tasks or [{"id": "q1", "question": "count", "goal": "count", "depends_on": []}],
        "tool_intents": [{"id": "t1", "task_id": "q1", "tool": tool, "argument_intent": params or {}}],
        "clarification": {"needed": False, "question": "", "reason_code": ""},
    }


def judge(eid="req:e1", enough=True):
    return {
        "tasks": [{
            "task_id": "q1", "enough": enough,
            "accepted_evidence_ids": [eid] if enough else [],
            "rejected_evidence": [], "missing_question_parts": [] if enough else ["count"],
        }],
        "uncovered_question_parts": [] if enough else ["count"],
    }


def answer(eid="req:e1"):
    return {
        "answer": "Current database contains 3 records.",
        "claims": [{"claim": "Current database contains 3 records.", "evidence_ids": [eid]}],
        "limitations": [], "confidence": "high",
        "needs_clarification": False, "clarification_question": "",
    }


class V16NonLlmSmokeTests(unittest.TestCase):
    def setUp(self):
        self.catalog = catalog()
        self.gate = V16Gate(self.catalog)
        self.compiler = ToolCallCompiler(self.catalog)
        self.task = Task(id="q1", question="q", goal="g")

    def gate_call(self, call, **overrides):
        args = {
            "completed_evidence": set(), "current_round_evidence": set(),
            "completed_tasks": set(), "tasks": {"q1": self.task}, "seen_fingerprints": set(),
            "constraints": UserConstraints(),
        }
        args.update(overrides)
        return self.gate.evaluate(call, **args)

    def test_01_catalog_three_views_hide_and_expose_schema(self):
        assert_tool_spec_coverage()
        self.catalog.assert_planner_view_is_opaque()
        self.assertNotIn("columns_by_table", str(self.catalog.planner_view()))
        self.assertIn("operators", self.catalog.gate_view())
        self.assertIn("columns_by_table", str(self.catalog.executor_view()))
        self.assertNotIn("pmid", self.catalog.fields)
        self.assertNotIn("lc50", self.catalog.fields)

    def test_01b_compiler_rejects_legacy_scope_shapes(self):
        intent = ToolIntent(
            id="t1", task_id="q1", tool="top_values",
            argument_intent={
                "field_concept": "target_gene",
                "scope": {"filters": [{"field": "target_pest", "operator": "eq", "value": "Plutella xylostella"}]},
            },
        )
        result = self.compiler.compile_intent(
            intent, tasks={"q1"}, evidence=[], intent_evidence_ids={}, intent_tools={"t1": "top_values"}
        )
        self.assertFalse(result.allowed)
        self.assertEqual("compiler_invalid_scope", result.reason_code)

    def test_01c_compiler_compiles_tool_intent(self):
        intent = ToolIntent(
            id="tc1", task_id="q1", tool="effect_numeric_extract",
            argument_intent={
                "effect_fields": ["knockdown_efficiency", "rnai_efficiency_on_phenotype"],
                "scope": [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "Plutella xylostella",
                }],
            },
        )
        result = self.compiler.compile_intent(
            intent, tasks={"q1"}, evidence=[], intent_evidence_ids={}, intent_tools={"tc1": "effect_numeric_extract"}
        )
        self.assertTrue(result.allowed)
        self.assertIn("knockdown_efficiency", result.call.params["effect_fields"])
        self.assertEqual("target_pest", result.call.params["scope"][0]["field_concept"])

    def test_01d_compiler_rejects_unknown_slot_and_path(self):
        unknown_slot = ToolIntent(
            id="bad-slot", task_id="q1", tool="top_values",
            argument_intent={"field_concept": "target_gene", "invented": "x"},
        )
        result = self.compiler.compile_intent(
            unknown_slot, tasks={"q1"}, evidence=[], intent_evidence_ids={},
            intent_tools={"bad-slot": "top_values"},
        )
        self.assertEqual("compiler_invalid_intent_shape", result.reason_code)

        source = evidence("req:e1", facts={"candidates": [{"value": "Plutella xylostella"}]})
        source = source.model_copy(update={"tool": "entity_value_search", "evidence_role": "binding_evidence"})
        bad_path = ToolIntent(
            id="bad-path", task_id="q1", tool="count_records",
            argument_intent={"scope": [{
                "field_concept": "target_pest", "operator": "eq",
                "value_from": {"evidence_id": "req:e1", "path": "$.result.rows[0].value"},
            }]},
        )
        result = self.compiler.compile_intent(
            bad_path, tasks={"q1"}, evidence=[source], intent_evidence_ids={},
            intent_tools={"bad-path": "count_records"},
        )
        self.assertEqual("compiler_invalid_intent_shape", result.reason_code)

        good_path = bad_path.model_copy(update={"argument_intent": {"scope": [{
            "field_concept": "target_pest", "operator": "eq",
            "value_from": {"evidence_id": "req:e1", "output": "canonical_value"},
        }]}})
        result = self.compiler.compile_intent(
            good_path, tasks={"q1"}, evidence=[source], intent_evidence_ids={},
            intent_tools={"bad-path": "count_records"},
        )
        self.assertTrue(result.allowed)

    def test_01e_planner_rejects_legacy_tool_calls_output(self):
        planner = Planner(lambda *_: {
            "tasks": [{"id": "q1", "question": "count", "goal": "count"}],
            "tool_calls": [{"id": "t1", "task_id": "q1", "tool": "count_records", "params": {}}],
        })
        with self.assertRaisesRegex(StageContractError, "tool_calls"):
            planner.run({"existing_tasks": []})

    def test_01f_shape_guard_rejects_legacy_shapes_and_allows_canonical(self):
        guard = PlannerOutputShapeGuard()
        legacy = plan(tool="top_values", params={
            "field_concept": "target_gene",
            "filters": [{"field": "target_pest", "value": "diamondback moth"}],
            "value_from": "ti1.canonical_value",
        })
        legacy["tool_intents"][0]["argument_intent"]["field_concepts"] = [{"field": "target_gene"}]
        output = PlannerOutput.model_validate(legacy)
        violations = guard.validate(output)
        reasons = {item.reason for item in violations}
        self.assertIn("non_canonical_intent_shape", reasons)
        self.assertIn("tool_slot_mismatch", reasons)

        canonical = Planner(lambda *_: plan())._validate(plan(tool="top_values", params={
            "field_concept": "target_gene",
            "scope": [{
                "field_concept": "target_pest",
                "operator": "eq",
                "value_from": {"tool_intent_id": "ti1", "output": "canonical_value"},
            }],
            "limit": 20,
        }), {})
        self.assertEqual((), guard.validate(canonical))

    def test_01g_planner_leaves_noncanonical_shape_for_workflow_validator(self):
        invalid = plan(tool="top_values", params={
            "target_pest": {"operator": "eq", "value": "Plutella xylostella"},
            "field_concept": "target_gene",
        })
        llm = ScriptedLlm([invalid], [], [])
        output, _ = Planner(llm).run({"existing_tasks": []})
        self.assertEqual(("t1",), tuple(item.id for item in output.tool_intents))
        self.assertIn(
            "non_canonical_intent_shape",
            {item.reason for item in PlannerOutputShapeGuard().validate(output)},
        )
        self.assertEqual([], llm.outputs["planner"])

    def test_02_catalog_strict_schema_drift_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "absent"):
            V16EvidenceCatalog(table_columns={table: ["ID"] for table in physical_columns()}, strict_registry=True)

    def test_03_per_tool_params_reject_bad_shape(self):
        call = ToolCall(id="t1", task_id="q1", tool="top_values", params={"limit": 5})
        result = self.gate_call(call)
        self.assertFalse(result.allowed)
        self.assertTrue(result.offending_path.startswith("params"))

        specific_count = ToolCall(
            id="t2", task_id="q1", tool="count_by_field_value",
            params={"field_concept": "target_pest"},
        )
        specific_result = self.gate_call(specific_count)
        self.assertEqual("invalid_tool_shape", specific_result.reason_code)

    def test_04_gate_reason_has_path_no_repair(self):
        call = ToolCall(id="t1", task_id="q1", tool="count_records", params={"table_group": "bad"})
        result = self.gate_call(call)
        self.assertEqual("invalid_table_group", result.reason_code)
        self.assertEqual("params.table_group", result.offending_path)
        self.assertNotIn("suggest", result.model_dump())

        rows_call = ToolCall(
            id="t2", task_id="q1", tool="rows_by_filters",
            params={"table_group": "invalid_group", "scope": [], "limit": 20},
        )
        rows_result = self.gate_call(rows_call)
        self.assertFalse(rows_result.allowed)
        self.assertEqual("invalid_table_group", rows_result.reason_code)
        self.assertEqual("params.table_group", rows_result.offending_path)

        bad_operator = ToolCall(
            id="t3", task_id="q1", tool="rows_by_filters",
            params={"scope": [{"field_concept": "target_pest", "operator": "contains", "value": "x"}]},
        )
        operator_result = self.gate_call(bad_operator)
        self.assertFalse(operator_result.allowed)
        self.assertEqual("invalid_operator", operator_result.reason_code)
        self.assertEqual("params.scope.0.operator", operator_result.offending_path)

    def test_04a_planner_validator_rejects_noncanonical_operator(self):
        output = PlannerOutput.model_validate(plan(
            tool="rows_by_filters",
            params={"scope": [{"field_concept": "target_pest", "operator": "=", "value": "x"}]},
        ))
        violations = PlannerOutputShapeGuard().validate(output)
        self.assertTrue(any(item.reason == "non_canonical_intent_shape" for item in violations))
        self.assertTrue(any(item.path.endswith(".operator") for item in violations))

    def test_05_value_origin_requires_completed_dependency(self):
        call = ToolCall(id="t1", task_id="q1", tool="count_records", params={
            "scope": [{"field_concept": "target_pest", "operator": "eq", "value": "小菜蛾", "value_origin": "s:e1"}]
        })
        self.assertEqual("dependency_not_ready", self.gate_call(call, current_round_evidence={"s:e1"}).reason_code)
        self.assertTrue(self.gate_call(call, completed_evidence={"s:e1"}).allowed)

        gene = ToolCall(id="t2", task_id="q1", tool="count_records", params={
            "scope": [{"field_concept": "target_gene", "operator": "eq", "value": "vATPase"}]
        })
        self.assertEqual("missing_value_origin", self.gate_call(gene).reason_code)

        list_value = ToolCall(id="t3", task_id="q1", tool="count_records", params={
            "scope": [{"field_concept": "target_pest", "operator": "in", "value": ["小菜蛾"]}]
        })
        self.assertEqual("missing_value_origin", self.gate_call(list_value).reason_code)

    def test_06_supported_subset_execution(self):
        tables = self.catalog.execution_tables({"transgenic_plant"}, "all_rnai_tables")
        self.assertEqual(("higs",), tables)

    def test_06a_judge_sanitizes_internal_reason_codes(self):
        raw = {
            "tasks": [{
                "task_id": "q1",
                "enough": False,
                "accepted_evidence_ids": [],
                "rejected_evidence": [{
                    "evidence_id": "e1",
                    "reason_code": "tool_path_mismatch",
                }],
                "missing_question_parts": ["count"],
            }],
            "uncovered_question_parts": ["count"],
        }
        output, normalized = Judge(lambda *_: raw).run({})
        self.assertEqual("insufficient_coverage", output.tasks[0].rejected_evidence[0].reason_code)
        self.assertEqual("insufficient_coverage", normalized["tasks"][0]["rejected_evidence"][0]["reason_code"])

    def test_07_empty_and_tool_error_evidence_types(self):
        class EmptyDb:
            def __init__(self):
                self.closed = False
            def execute(self, sql, values):
                class Cursor:
                    def fetchall(self):
                        return []
                return Cursor()
            def close(self):
                self.closed = True
        executor = V16ToolExecutor(self.catalog, connection_factory=lambda: (EmptyDb(), {}))
        call = ToolCall(id="t1", task_id="q1", tool="rows_by_filters", params={"field_concepts": ["id"]})
        self.assertEqual("empty_evidence", executor.execute(call, round_number=1, evidence_id="e1").kind)
        broken = V16ToolExecutor(self.catalog, connection_factory=lambda: (_ for _ in ()).throw(RuntimeError("db down")))
        self.assertEqual("tool_error_evidence", broken.execute(call, round_number=1, evidence_id="e2").kind)

    def test_08_text_tool_context_and_policy(self):
        call = ToolCall(id="t1", task_id="q1", tool="text_field_search", params={"field_concept": "reference", "query": "RNAi"})
        self.assertTrue(self.gate_call(call).allowed)
        invalid = ToolCall(
            id="t2", task_id="q1", tool="text_field_search",
            params={"field_concept": "target_gene", "query": "RNAi"},
        )
        self.assertEqual("text_search_not_allowed", self.gate_call(invalid).reason_code)

    def test_09_effect_parser_patterns_and_units(self):
        reduction = parse_effect("expression reduced by 72.5%")
        lc50 = parse_effect("LC50: 3.2 mg/L")
        self.assertEqual(("percent", "decrease", "%"), (reduction["metric"], reduction["direction"], reduction["unit"]))
        self.assertEqual(("LC50", "mg/L"), (lc50["metric"], lc50["unit"]))

    def test_10_judge_cannot_accept_error_evidence(self):
        workflow = EvidenceWorkflowV16(llm_call=lambda *_: {}, catalog=self.catalog, executor=FakeExecutor())
        bad = evidence()
        bad = bad.model_copy(update={"kind": "tool_error_evidence", "status": "failed"})
        with self.assertRaisesRegex(V16WorkflowError, "accepted rejected/error"):
            workflow._validate_judge(JudgeOutput.model_validate(judge()), [bad], {"q1": self.task})

    def test_10a_judge_cannot_accept_binding_evidence_as_answer(self):
        workflow = EvidenceWorkflowV16(llm_call=lambda *_: {}, catalog=self.catalog, executor=FakeExecutor())
        binding = evidence().model_copy(update={"evidence_role": "binding_evidence"})
        with self.assertRaisesRegex(V16WorkflowError, "binding evidence"):
            workflow._validate_judge(JudgeOutput.model_validate(judge()), [binding], {"q1": self.task})

    def test_10b_unknown_evidence_failure_is_diagnostic(self):
        workflow = EvidenceWorkflowV16(llm_call=lambda *_: {}, catalog=self.catalog, executor=FakeExecutor())
        with self.assertRaises(V16WorkflowError) as caught:
            workflow._validate_judge(
                JudgeOutput.model_validate(judge("short-id")),
                [evidence("req:e1")],
                {"q1": self.task},
                round_number=2,
                compiled_tool_calls=(ToolCall(id="t1", task_id="q1", tool="count_records"),),
            )
        failure = caught.exception.failure
        self.assertEqual(("req:e1",), failure.known_evidence_ids)
        self.assertEqual(("short-id",), failure.judge_accepted_ids)
        self.assertEqual(("q1",), failure.task_ids)

    def test_11_composer_citation_isolation(self):
        output = ComposerOutput.model_validate(answer("e2"))
        result = validate_composed_answer(output, [evidence("e1")], JudgeOutput.model_validate(judge("e1")))
        self.assertFalse(result.valid)
        self.assertIn("composer cited evidence outside accepted set", result.violations)

    def test_11b_composer_normalizes_short_ids_and_rejects_binding_evidence(self):
        accepted = evidence("session:test:e1")
        normalized = Composer.normalize_citations(
            ComposerOutput.model_validate(answer("E1")),
            [accepted],
        )
        self.assertEqual(("session:test:e1",), normalized.used_evidence_ids)
        binding = accepted.model_copy(update={"evidence_role": "binding_evidence"})
        result = validate_composed_answer(
            normalized, [binding], JudgeOutput.model_validate(judge("session:test:e1"))
        )
        self.assertFalse(result.valid)
        self.assertIn("composer cited binding evidence", result.violations)

    def test_11c_composer_normalizes_missing_clarification_question(self):
        composer = Composer(lambda *_: {
            "answer": "Need no clarification.",
            "claims": [{"claim": "Need no clarification.", "evidence_ids": ["req:e1"]}],
            "limitations": [],
            "confidence": "high",
            "needs_clarification": False,
            "clarification_question": None,
        })
        output, raw = composer.run({"accepted_evidence": []})
        self.assertFalse(output.needs_clarification)
        self.assertEqual("", output.clarification_question)
        self.assertEqual("", raw["clarification_question"])

    def test_11d_composer_rejects_empty_clarification_question_when_needed(self):
        composer = Composer(lambda *_: {
            "answer": "Need clarification.",
            "claims": [],
            "limitations": [],
            "confidence": "low",
            "needs_clarification": True,
            "clarification_question": "",
        })
        with self.assertRaises(StageContractError):
            composer.run({"accepted_evidence": []})

    def test_11e_value_search_produces_binding_evidence(self):
        class ValueExecutor(FakeExecutor):
            def execute(self, call, *, round_number, evidence_id):
                item = evidence(evidence_id, call.task_id, {"candidates": [{"value": "Plutella xylostella"}]})
                return item.model_copy(update={
                    "tool": call.tool,
                    "evidence_role": "binding_evidence" if call.tool == "entity_value_search" else "answer_evidence",
                })

        binding = ValueExecutor().execute(
            ToolCall(
                id="t1", task_id="q1", tool="entity_value_search",
                params={"field_concept": "target_pest", "query": "small moth"},
            ),
            round_number=1, evidence_id="req:e1",
        )
        self.assertEqual("binding_evidence", binding.evidence_role)

    def test_12_multitask_derive_copies_no_new_facts(self):
        items = [evidence("e1", "q1"), evidence("e2", "q2", {"total": 4})]
        judged = JudgeOutput.model_validate({
            "tasks": [
                {"task_id": "q1", "enough": True, "accepted_evidence_ids": ["e1"], "rejected_evidence": [], "missing_question_parts": []},
                {"task_id": "q2", "enough": True, "accepted_evidence_ids": ["e2"], "rejected_evidence": [], "missing_question_parts": []},
            ],
            "uncovered_question_parts": [],
        })
        bundle = derive_evidence_bundle(items, judged)
        self.assertEqual({"total": 3}, bundle.tasks["q1"][0]["facts"])
        self.assertNotIn("claims", bundle.model_dump())

    def test_13_workflow_trace_and_timings(self):
        llm = ScriptedLlm([plan()], [judge()], [answer()])
        result = EvidenceWorkflowV16(llm_call=llm, catalog=self.catalog, executor=FakeExecutor()).run("count", request_id="req")
        self.assertEqual("answer", result.terminal)
        self.assertEqual("req:e1", result.evidence[0].id)
        self.assertTrue(result.rounds[0].planner_raw)
        self.assertGreaterEqual(result.timings.derive_ms, 0)
        self.assertGreater(result.rounds[0].planner_input_chars, 0)
        self.assertGreater(result.timings.planner_input_est_tokens, 0)

    def test_14_judge_contract_failure_is_classified_and_keeps_raw(self):
        llm = ScriptedLlm([plan()], [{"tasks": [{"id": "q1"}]}], [])
        with self.assertRaises(V16WorkflowError) as caught:
            EvidenceWorkflowV16(llm_call=llm, catalog=self.catalog, executor=FakeExecutor()).run("count", request_id="req")
        self.assertEqual("judge", caught.exception.failure.stage)
        self.assertEqual("q1", caught.exception.failure.raw_output["tasks"][0]["id"])

    def test_15_session_evidence_ids_continue_across_turns(self):
        class RankedExecutor(FakeExecutor):
            def execute(self, call, *, round_number, evidence_id):
                if call.tool == "top_values":
                    return evidence(
                        evidence_id,
                        call.task_id,
                        {"ranked_items": [{"value": "Plutella xylostella", "count": 3}]},
                    ).model_copy(update={"tool": "top_values"})
                return super().execute(call, round_number=round_number, evidence_id=evidence_id)

        first = EvidenceWorkflowV16(
            llm_call=ScriptedLlm(
                [plan(tool="top_values", params={"field_concept": "target_pest"})],
                [judge("s:e1")],
                [answer("s:e1")],
            ),
            catalog=self.catalog,
            executor=RankedExecutor(),
        ).run("count", request_id="req", session_state=SessionState(session_id="s"))
        eid = first.evidence[0].id
        second_plan = plan(tool="count_by_field_value", params={
            "field_concept": "target_pest",
            "value_from": {"evidence_id": eid, "output": "ranked_value"},
        })
        second_eid = "s:e2"
        second = EvidenceWorkflowV16(
            llm_call=ScriptedLlm([second_plan], [judge(second_eid)], [answer(second_eid)]),
            catalog=self.catalog, executor=RankedExecutor(),
        ).run("followup", request_id="req2", session_state=first.session_state)
        self.assertEqual(second_eid, second.evidence[-1].id)

    def test_16_session_store_serializes_same_session(self):
        store = SessionStore()
        order = []
        def worker(name):
            with store.request("same"):
                order.append(f"{name}-start")
                time.sleep(0.02)
                order.append(f"{name}-end")
        first = threading.Thread(target=worker, args=("a",))
        second = threading.Thread(target=worker, args=("b",))
        first.start(); second.start(); first.join(); second.join()
        self.assertIn(order, [
            ["a-start", "a-end", "b-start", "b-end"],
            ["b-start", "b-end", "a-start", "a-end"],
        ])

    def test_17_router_is_high_confidence_only(self):
        router = V16Router()
        self.assertEqual("answer", router.route("What is RNA interference?").route)
        self.assertEqual("evidence", router.route("How many database records exist?").route)
        mixed = router.route("What is RNA interference? Also how many database records exist?")
        self.assertEqual("clarification_candidate", mixed.route)
        uncertain = router.route("Analyze whether this target is worth studying.")
        self.assertEqual("clarification_candidate", uncertain.route)

    def test_17b_value_grounding_generalizes_beyond_one_species(self):
        for species in ("Plutella xylostella", "Tuta absoluta", "Spodoptera exigua"):
            call = ToolCall(
                id=f"count-{species}", task_id="q1", tool="count_by_field_value",
                params={"field_concept": "target_pest", "value": species},
            )
            self.assertTrue(self.gate_call(call).allowed)

        common_name = ToolCall(id="common", task_id="q1", tool="count_records", params={
            "scope": [{"field_concept": "target_pest", "operator": "eq", "value": "small diamondback moth"}]
        })
        self.assertEqual("missing_value_origin", self.gate_call(common_name).reason_code)

        gene_contains = ToolCall(id="gene", task_id="q1", tool="count_records", params={
            "scope": [{"field_concept": "target_gene", "operator": "contains", "value": "vATPase"}]
        })
        self.assertEqual("invalid_operator", self.gate_call(gene_contains).reason_code)

    def test_18_tool_semantics_are_distinct(self):
        def query(sql, _values):
            if "GROUP BY" in sql:
                return [{"value": "A", "count": 3}, {"value": "B", "count": 1}]
            return [{"count": 2}]

        tools = DatabaseTools(self.catalog, query)
        top = tools.top_values(
            ToolCall(
                id="t1", task_id="q1", tool="top_values",
                params={"field_concept": "target_pest"},
            ).validated_params(),
            ("sigs",),
        )
        distribution = tools.value_distribution(
            ToolCall(
                id="t2", task_id="q1", tool="value_distribution",
                params={"field_concept": "target_pest"},
            ).validated_params(),
            ("sigs",),
        )
        specific = tools.count_by_field_value(
            CountByFieldValueParams(
                field_concept="target_pest",
                value="Plutella xylostella",
            ),
            ("sigs",),
        )
        self.assertIn("ranked_items", top)
        self.assertIn("distribution_items", distribution)
        self.assertAlmostEqual(0.75, distribution["distribution_items"][0]["share"])
        self.assertEqual(2, specific["count"])

    def test_19_materializes_value_from_completed_evidence(self):
        candidate = evidence("req:e1", facts={
            "candidates": [{"value": "Plutella xylostella", "count": 3}]
        })
        call = ToolCall(id="t2", task_id="q1", tool="count_records", params={
            "scope": [{
                "field_concept": "target_pest",
                "operator": "eq",
                "value": "小菜蛾",
                "value_from_evidence": {
                    "evidence_id": "req:e1",
                    "path": "candidates.0.value",
                },
            }]
        })
        resolved = materialize_evidence_values(call, [candidate])
        self.assertEqual("Plutella xylostella", resolved.params["scope"][0]["value"])

        broken = call.model_copy(update={"params": {
            "scope": [{
                "field_concept": "target_pest",
                "operator": "eq",
                "value": "小菜蛾",
                "value_from_evidence": {
                    "evidence_id": "req:e1",
                    "path": "candidates.9.value",
                },
            }]
        }})
        with self.assertRaises(IndexError):
            materialize_evidence_values(broken, [candidate])

    def test_19b_materializes_row_ids_for_followup_scope(self):
        source = evidence("req:e1", facts={
            "rows": [
                {"id": "RNAI_SIGS_1", "matched_text": "reduced by 41.4%"},
                {"id": "RNAI_SIGS_2", "matched_text": "reduced by 52.3%"},
            ],
            "row_count": 2,
        }).model_copy(update={"tool": "text_field_search", "evidence_role": "binding_evidence"})
        intent = ToolIntent(
            id="ti2",
            task_id="q1",
            tool="effect_numeric_extract",
            argument_intent={
                "effect_fields": ["phenotypic_result"],
                "scope": [{
                    "field_concept": "id",
                    "operator": "in",
                    "value_from": {"tool_intent_id": "ti1", "output": "rows"},
                }],
            },
        )
        result = self.compiler.compile_intent(
            intent,
            tasks={"q1"},
            evidence=[source],
            intent_evidence_ids={"ti1": "req:e1"},
            intent_tools={"ti1": "text_field_search", "ti2": "effect_numeric_extract"},
        )
        self.assertTrue(result.allowed)
        self.assertEqual("rows", result.call.params["scope"][0]["value_from_evidence"]["path"])
        resolved = materialize_evidence_values(result.call, [source])
        self.assertEqual(["RNAI_SIGS_1", "RNAI_SIGS_2"], resolved.params["scope"][0]["value"])

    def test_20_compiler_rejects_bare_value_origin(self):
        intent = ToolIntent(
            id="tc1",
            task_id="q1",
            tool="count_by_field_value",
            argument_intent={
                "field_concept": "target_pest",
                "value": "Plutella xylostella",
                "value_origin": "req:e1",
            },
        )
        result = self.compiler.compile_intent(
            intent,
            tasks={"q1"},
            evidence=[evidence("req:e1")],
            intent_evidence_ids={},
            intent_tools={"tc1": "count_by_field_value"},
        )
        self.assertFalse(result.allowed)
        self.assertEqual("compiler_invalid_intent_shape", result.reason_code)

    def test_21_planner_allows_value_search_execution_step_dependency(self):
        planned = {
            "tasks": [
                {"id": "ground", "question": "resolve species", "goal": "ground", "depends_on": []},
                {"id": "answer", "question": "count records", "goal": "count", "depends_on": ["ground"]},
            ],
            "tool_intents": [
                {
                    "id": "t1",
                    "task_id": "ground",
                    "tool": "entity_value_search",
                    "argument_intent": {"field_concept": "target_pest", "query": "diamondback moth"},
                },
                {
                    "id": "t2",
                    "task_id": "answer",
                    "tool": "count_by_field_value",
                    "argument_intent": {
                        "field_concept": "target_pest",
                        "value_from": {"tool_intent_id": "t1", "output": "canonical_value"},
                    },
                },
            ],
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm([planned], [], [])
        output, _ = Planner(llm).run({"question": "count diamondback moth records"})
        self.assertEqual([], llm.outputs["planner"])
        self.assertEqual(("ground", "answer"), tuple(task.id for task in output.tasks))

    def test_22_materialization_preserves_compare_shape_and_supports_scopes(self):
        candidate = evidence("req:e1", facts={"candidates": [{"value": "Plutella xylostella"}]})
        compare = ToolCall(
            id="t1",
            task_id="q1",
            tool="compare_counts",
            params={"field_concept": "target_pest", "values": ["A", "B"]},
        )
        resolved_compare = materialize_evidence_values(compare, [candidate])
        self.assertNotIn("scope", resolved_compare.params)

        scoped = ToolCall(
            id="t2",
            task_id="q1",
            tool="compare_counts",
            params={
                "field_concept": "target_pest",
                "values": ["A", "B"],
                "scopes": [[{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value_from_evidence": {"evidence_id": "req:e1", "path": "candidates.0.value"},
                }]],
            },
        )
        resolved_scoped = materialize_evidence_values(scoped, [candidate])
        self.assertEqual("Plutella xylostella", resolved_scoped.params["scopes"][0][0]["value"])

    def test_23_effect_projection_keeps_numeric_and_raw_records(self):
        item = evidence("req:e1", facts={
            "effect_records": [{"metric": "mortality", "value": 75, "unit": "%"}],
            "raw_effect_records": [{
                "text": "strong phenotype reduction",
                "has_numeric_token": False,
            }],
            "records_examined": 2,
        }).model_copy(update={"tool": "effect_numeric_extract"})
        projected = judge_facts(item)
        self.assertEqual(1, len(projected["numeric_items_top"]))
        self.assertEqual(1, len(projected["raw_effect_items_top"]))
        self.assertEqual(1, projected["unparsed_count"])
        self.assertEqual(1, projected["qualitative_without_number_count"])
        self.assertEqual(1, len(projected["qualitative_without_number_top"]))

    def test_24_distribution_percentage_rounding_is_supported(self):
        item = evidence("req:e1", facts={
            "distribution_items": [
                {"value": "A", "count": 3, "share": 0.7496},
                {"value": "B", "count": 1, "share": 0.2504},
            ],
        }).model_copy(update={"tool": "value_distribution"})
        output = ComposerOutput.model_validate({
            "answer": "A represents 75.0% across 2 categories.",
            "claims": [{"claim": "A represents 75.0% across 2 categories.", "evidence_ids": ["req:e1"]}],
            "limitations": [],
            "confidence": "high",
            "needs_clarification": False,
            "clarification_question": "",
        })
        validate_composed_answer(output, [item], JudgeOutput.model_validate(judge("req:e1")))
        self.assertTrue(composer_evidence_summary(item)["numeric_atoms"])

    def test_25_rejected_evidence_cannot_support_composer_claim(self):
        output = ComposerOutput.model_validate(answer("rejected:e1"))
        result = validate_composed_answer(
            output, [evidence("accepted:e1")], JudgeOutput.model_validate(judge("accepted:e1"))
        )
        self.assertFalse(result.valid)

    def test_26_cross_metric_combined_ranking_remains_forbidden(self):
        item = evidence("req:e1", facts={
            "effect_records": [
                {"metric": "mortality", "value": 75, "unit": "%"},
                {"metric": "LC50", "value": 2.5, "unit": "mg/L"},
            ],
        }).model_copy(update={"tool": "effect_numeric_extract"})
        output = ComposerOutput.model_validate({
            "answer": "The best overall target has an overall rank of 1.",
            "claims": [{"claim": "Mortality is 75%.", "evidence_ids": ["req:e1"]}],
            "limitations": [],
            "confidence": "low",
            "needs_clarification": False,
            "clarification_question": "",
        })
        result = validate_composed_answer(
            output, [item], JudgeOutput.model_validate(judge("req:e1"))
        )
        self.assertFalse(result.valid)
        self.assertIn("cross-metric effect ranking forbidden", result.violations)

    def test_27_same_plan_dependency_executes_before_judge(self):
        class ChainExecutor(FakeExecutor):
            def execute(self, call, *, round_number, evidence_id):
                if call.tool == "entity_value_search":
                    return evidence(
                        evidence_id, call.task_id,
                        {"candidates": [{"value": "Plutella xylostella"}]},
                    ).model_copy(update={
                        "tool": call.tool,
                        "evidence_role": "binding_evidence",
                        "source_params": call.params,
                    })
                self.assert_scope(call)
                return evidence(
                    evidence_id, call.task_id,
                    {"ranked_items": [{"value": "vATPase", "count": 3}]},
                ).model_copy(update={"tool": "top_values", "source_params": call.params})

            @staticmethod
            def assert_scope(call):
                assert call.params["scope"][0]["value"] == "Plutella xylostella"

        planned = {
            "tasks": [{"id": "q1", "question": "popular genes", "goal": "rank genes"}],
            "tool_intents": [
                {
                    "id": "search", "task_id": "q1", "tool": "entity_value_search",
                    "argument_intent": {
                        "field_concept": "target_pest", "query": "small diamondback moth",
                    },
                },
                {
                    "id": "rank", "task_id": "q1", "tool": "top_values",
                    "argument_intent": {
                        "field_concept": "target_gene",
                        "scope": [{
                            "field_concept": "target_pest",
                            "operator": "eq",
                            "value_from": {
                                "tool_intent_id": "search",
                                "output": "canonical_value",
                            },
                        }],
                    },
                },
            ],
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm(
            [planned],
            [judge("req:e2")],
            [{
                "answer": "vATPase is the most frequent value.",
                "claims": [{
                    "claim": "vATPase is the most frequent value.",
                    "evidence_ids": ["req:e2"],
                }],
                "limitations": [], "confidence": "high",
                "needs_clarification": False, "clarification_question": "",
            }],
        )
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=ChainExecutor(),
        ).run("small diamondback moth popular genes", request_id="req")
        self.assertEqual(["entity_value_search", "top_values"], [item.tool for item in result.evidence])
        self.assertEqual([], llm.outputs["planner"])
        self.assertEqual([], llm.outputs["judge"])

    def test_27b_task_dependency_unlocks_after_binding_evidence(self):
        class ChainExecutor(FakeExecutor):
            def execute(self, call, *, round_number, evidence_id):
                if call.tool == "entity_value_search":
                    return evidence(
                        evidence_id, call.task_id,
                        {"candidates": [{"value": "Plutella xylostella"}]},
                    ).model_copy(update={
                        "tool": call.tool,
                        "evidence_role": "binding_evidence",
                        "source_params": call.params,
                    })
                return evidence(
                    evidence_id, call.task_id,
                    {"ranked_items": [{"value": "vATPase", "count": 3}]},
                ).model_copy(update={"tool": "top_values", "source_params": call.params})

        planned = {
            "tasks": [
                {"id": "ground", "question": "resolve species", "goal": "ground", "depends_on": []},
                {"id": "answer", "question": "popular genes", "goal": "rank genes", "depends_on": ["ground"]},
            ],
            "tool_intents": [
                {
                    "id": "search", "task_id": "ground", "tool": "entity_value_search",
                    "argument_intent": {"field_concept": "target_pest", "query": "diamondback moth"},
                },
                {
                    "id": "rank", "task_id": "answer", "tool": "top_values",
                    "argument_intent": {
                        "field_concept": "target_gene",
                        "scope": [{
                            "field_concept": "target_pest",
                            "operator": "eq",
                            "value_from": {"tool_intent_id": "search", "output": "canonical_value"},
                        }],
                    },
                },
            ],
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm([planned], [{
            "tasks": [{
                "task_id": "answer", "enough": True,
                "accepted_evidence_ids": ["req:e2"],
                "rejected_evidence": [], "missing_question_parts": [],
            }],
            "uncovered_question_parts": [],
        }], [answer("req:e2")])
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=ChainExecutor(),
        ).run("small diamondback moth popular genes", request_id="req")
        self.assertEqual(["entity_value_search", "top_values"], [item.tool for item in result.evidence])
        self.assertFalse(any(
            item.reason_code == "dependency_not_ready"
            and item.facts.get("offending_path") == "task.depends_on"
            for item in result.evidence
        ))

    def test_27c_canonicalization_clarification_is_treated_as_premature(self):
        planner = PlannerOutput(
            tasks=(Task(id="q1", question="resolve species and rank genes", goal="rank genes"),),
            tool_intents=(
                ToolIntent(
                    id="search",
                    task_id="q1",
                    tool="entity_value_search",
                    argument_intent={"field_concept": "target_pest", "query": "small cabbage moth"},
                ),
                ToolIntent(
                    id="rank",
                    task_id="q1",
                    tool="top_values",
                    argument_intent={
                        "field_concept": "target_gene",
                        "scope": [{
                            "field_concept": "target_pest",
                            "operator": "eq",
                            "value_from": {"tool_intent_id": "search", "output": "canonical_value"},
                        }],
                    },
                ),
            ),
            clarification=Clarification(
                needed=True,
                question="What is the canonical Chinese name for Plutella xylostella?",
                reason_code="needs_canonical_value",
            ),
        )
        self.assertTrue(
            EvidenceWorkflowV16._premature_clarification_should_enter_judge(
                "What are the most common target genes in small cabbage moth?",
                planner,
            )
        )

    def test_28_top_limit_and_compare_derivations_are_supported(self):
        ranked = evidence(
            "req:e1",
            facts={"ranked_items": [{"value": "A", "count": 3}]},
        ).model_copy(update={"tool": "top_values", "source_params": {"limit": 10}})
        ranked_answer = ComposerOutput.model_validate({
            "answer": "The requested top 10 includes A with 3 records.",
            "claims": [{
                "claim": "The requested top 10 includes A with 3 records.",
                "evidence_ids": ["req:e1"],
            }],
            "limitations": [], "confidence": "high",
            "needs_clarification": False, "clarification_question": "",
        })
        validate_composed_answer(
            ranked_answer, [ranked], JudgeOutput.model_validate(judge("req:e1"))
        )

        compared = evidence(
            "req:e2",
            facts={"comparisons": [{"left_count": 9, "right_count": 3}]},
        ).model_copy(update={"tool": "compare_count_between_scopes"})
        compared_answer = ComposerOutput.model_validate({
            "answer": "The difference is 6 records and the ratio is 3.",
            "claims": [{
                "claim": "The difference is 6 records and the ratio is 3.",
                "evidence_ids": ["req:e2"],
            }],
            "limitations": [], "confidence": "high",
            "needs_clarification": False, "clarification_question": "",
        })
        validate_composed_answer(
            compared_answer, [compared], JudgeOutput.model_validate(judge("req:e2"))
        )

    def test_29_composer_failure_preserves_accepted_session_checkpoint(self):
        llm = ScriptedLlm(
            [plan()],
            [judge("s:e1")],
            [{
                "answer": "There are 999 records.",
                "claims": [{"claim": "There are 999 records.", "evidence_ids": ["s:e1"]}],
                "limitations": [], "confidence": "high",
                "needs_clarification": False, "clarification_question": "",
            }],
        )
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(),
        ).run("count", request_id="req", session_state=SessionState(session_id="s"))
        self.assertEqual("insufficient", result.terminal)
        self.assertEqual("s:e1", result.session_state.accepted_evidence_summaries[0]["id"])

    def test_30_field_roles_prevent_enum_search_on_effect_text(self):
        enum_call = ToolCall(
            id="enum", task_id="q1", tool="enum_value_search",
            params={"field_concept": "phenotypic_result", "query": "reduced"},
        )
        self.assertEqual("invalid_field_role", self.gate_call(enum_call).reason_code)

        effect_text_search = ToolCall(
            id="effect-text", task_id="q1", tool="effect_numeric_extract",
            params={
                "effect_fields": ["phenotypic_result"],
            },
        )
        self.assertTrue(self.gate_call(effect_text_search).allowed)

        effect_call = ToolCall(
            id="effect", task_id="q1", tool="effect_numeric_extract",
            params={
                "effect_fields": ["phenotypic_result"],
                "scope": [{
                    "field_concept": "target_gene",
                    "operator": "in",
                    "value": ["AChE1"],
                    "value_origin": "session:e1",
                }],
            },
        )
        self.assertTrue(
            self.gate_call(effect_call, completed_evidence={"session:e1"}).allowed
        )

        candidate = evidence(
            "req:e1", facts={"candidates": [{"value": "Plutella xylostella"}]},
        ).model_copy(update={"tool": "entity_value_search", "evidence_role": "binding_evidence"})
        self.assertEqual(1, judge_facts(candidate)["candidate_count"])

    def test_31_planner_catalog_is_semantic_and_compact(self):
        view = self.catalog.planner_compact_view()
        rendered = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
        self.assertNotIn("output_paths", rendered)
        self.assertNotIn("params_schema", rendered)
        self.assertNotIn("columns_by_table", rendered)
        self.assertLess(len(rendered), 4000)

        workflow = EvidenceWorkflowV16(
            llm_call=lambda *_: {}, catalog=self.catalog, executor=FakeExecutor()
        )
        context = workflow._planner_context(
            "q", 1, {}, [], JudgeOutput(tasks=()), SessionState(),
            UserConstraints(), {},
        )
        self.assertNotIn("catalog", context)
        self.assertIn('"tools"', workflow.planner._catalog_prefix)
        for tool in ("rows_by_filters", "top_values", "text_field_search", "value_distribution", "effect_numeric_extract"):
            self.assertIn("scope", view["tools"][tool]["in"])
            self.assertIn("limit", view["tools"][tool]["in"])

    def test_31b_rows_by_entity_requires_entity_scope(self):
        missing_scope = ToolCall(
            id="entity", task_id="q1", tool="rows_by_entity",
            params={"field_concepts": ["target_gene"]},
        )
        self.assertEqual("invalid_field_role", self.gate_call(missing_scope).reason_code)
        scoped = ToolCall(
            id="entity", task_id="q1", tool="rows_by_entity",
            params={
                "field_concepts": ["target_gene"],
                "scope": [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "Plutella xylostella",
                }],
            },
        )
        self.assertTrue(self.gate_call(scoped).allowed)

    def test_32_judge_context_excludes_old_rejected_answer_evidence(self):
        old = evidence("req:e1")
        current = evidence("req:e2")
        context, id_map = EvidenceWorkflowV16._judge_context(
            "count", {"q1": self.task}, [old, current],
            current_evidence_ids={"req:e2"}, retained_evidence_ids=set(),
        )
        self.assertEqual(["E2"], [item["id"] for item in context["answer_evidence"]])
        self.assertEqual([], context["rejected_evidence"])
        self.assertEqual({"E2": "req:e2"}, id_map)

    def test_33_compiler_rejects_flat_compare_scopes_and_accepts_canonical(self):
        intent = ToolIntent(
            id="compare", task_id="q1", tool="compare_count_between_scopes",
            argument_intent={
                "scopes": [
                    {
                        "field_concept": "target_pest",
                        "operator": "eq",
                        "value": "Plutella xylostella",
                    },
                    {
                        "field_concept": "target_pest",
                        "operator": "eq",
                        "value": "Spodoptera exigua",
                    },
                ],
                "limit": 1000,
            },
        )
        result = self.compiler.compile_intent(
            intent, tasks={"q1"}, evidence=[], intent_evidence_ids={},
            intent_tools={"compare": "compare_count_between_scopes"},
        )
        self.assertFalse(result.allowed)

        canonical = intent.model_copy(update={"argument_intent": {
            "scopes": [
                [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "Plutella xylostella",
                }],
                [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "Spodoptera exigua",
                }],
            ],
            "limit": 1000,
        }})
        result = self.compiler.compile_intent(
            canonical, tasks={"q1"}, evidence=[], intent_evidence_ids={},
            intent_tools={"compare": "compare_count_between_scopes"},
        )
        self.assertTrue(result.allowed)
        self.assertEqual(2, len(result.call.params["scopes"]))
        self.assertEqual(1, len(result.call.params["scopes"][0]))
        self.assertEqual(200, result.call.params["limit"])
        self.assertEqual({
            "requested_limit": 1000,
            "effective_limit": 200,
            "policy": "clamped",
        }, result.diagnostics["limit_policy"])

    def test_34_gate_rejection_returns_to_planner_once(self):
        rejected_plan = plan(
            tool="enum_value_search",
            params={"field_concept": "phenotypic_result", "query": "reduced"},
        )
        repaired_plan = plan(
            tool="effect_numeric_extract",
            params={
                "effect_fields": ["phenotypic_result"],
            },
        )
        llm = ScriptedLlm(
            [rejected_plan, repaired_plan],
            [judge("req:e1", enough=False), judge("req:e2")],
            [answer("req:e2")],
        )
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(),
        ).run("qualitative reduced effect", request_id="req")
        self.assertEqual("answer", result.terminal)
        self.assertEqual(2, len(result.rounds))
        self.assertEqual("invalid_field_role", result.evidence[0].reason_code)
        self.assertEqual("effect_numeric_extract", result.compiled_tool_calls[-1].tool)

    def test_34b_noncanonical_intent_enters_judge_then_planner_repairs(self):
        rejected_plan = plan(
            tool="top_values",
            params={
                "target_pest": {"operator": "eq", "value": "Plutella xylostella"},
                "field_concept": "target_gene",
            },
        )
        repaired_plan = plan(
            tool="top_values",
            params={
                "field_concept": "target_gene",
                "scope": [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value": "Plutella xylostella",
                }],
            },
        )
        llm = ScriptedLlm(
            [rejected_plan, repaired_plan],
            [judge("req:e1", enough=False), judge("req:e2")],
            [answer("req:e2")],
        )
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(),
        ).run("top genes in Plutella xylostella", request_id="req")
        self.assertEqual("answer", result.terminal)
        self.assertEqual("non_canonical_intent_shape", result.evidence[0].reason_code)
        self.assertEqual("top_values", result.compiled_tool_calls[-1].tool)

    def test_35_planner_regenerates_invalid_dependency_contract_once(self):
        invalid = plan()
        invalid["tool_intents"][0]["after"] = ["previous-turn-intent"]
        valid = plan()
        llm = ScriptedLlm([invalid, valid], [], [])
        output, _ = Planner(llm).run({"existing_tasks": []})
        self.assertEqual(("t1",), tuple(item.id for item in output.tool_intents))
        self.assertEqual([], llm.outputs["planner"])

    def test_35b_value_search_task_split_is_not_hard_failed(self):
        planned = {
            "tasks": [
                {"id": "ground", "question": "resolve species", "goal": "ground", "depends_on": []},
                {"id": "answer", "question": "count records", "goal": "count", "depends_on": ["ground"]},
            ],
            "tool_intents": [
                {
                    "id": "t1",
                    "task_id": "ground",
                    "tool": "entity_value_search",
                    "argument_intent": {"field_concept": "target_pest", "query": "diamondback moth"},
                },
                {
                    "id": "t2",
                    "task_id": "answer",
                    "tool": "count_by_field_value",
                    "argument_intent": {
                        "field_concept": "target_pest",
                        "value_from": {"tool_intent_id": "t1", "output": "canonical_value"},
                    },
                },
            ],
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm([planned], [], [])
        output, _ = Planner(llm).run({"question": "count diamondback moth records"})
        self.assertEqual(("ground", "answer"), tuple(task.id for task in output.tasks))
        self.assertEqual([], llm.outputs["planner"])

    def test_35c_workflow_repeated_failure_stops_insufficient(self):
        repeated = [
            plan(tool="top_values", params={"field_concept": "not_a_field"}),
            plan(tool="top_values", params={"field_concept": "not_a_field"}),
            plan(tool="top_values", params={"field_concept": "not_a_field"}),
        ]
        llm = ScriptedLlm(repeated, [
            judge("req:e1", enough=False),
            judge("req:e2", enough=False),
            judge("req:e3", enough=False),
        ], [{
            "answer": "Insufficient evidence.",
            "claims": [],
            "limitations": ["repeated failure"],
            "confidence": "low",
            "needs_clarification": False,
            "clarification_question": "",
        }])
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(), max_rounds=3,
        ).run("rank unknown field", request_id="req")
        self.assertEqual("insufficient", result.terminal)
        self.assertEqual("repeated_failure", result.stop_reason)
        self.assertEqual((), result.answer.claims)

    def test_36_cross_table_aggregates_use_global_math(self):
        def query(sql, values):
            table = "sigs" if '"sigs"' in sql else "higs"
            if "SELECT DISTINCT" in sql:
                return (
                    [{"value": "A"}, {"value": "B"}]
                    if table == "sigs"
                    else [{"value": "B"}, {"value": "C"}]
                )
            if "left_value" in sql:
                return (
                    [{"left_value": "A", "right_value": "X", "count": 4}]
                    if table == "sigs"
                    else [{"left_value": "A", "right_value": "X", "count": 5}]
                )
            return (
                [{"value": "A", "count": 100}, {"value": "B", "count": 90}]
                if table == "sigs"
                else [{"value": "B", "count": 90}, {"value": "C", "count": 20}]
            )

        tools = DatabaseTools(self.catalog, query)
        field = SingleFieldParams(field_concept="target_gene", limit=1)
        distinct = tools.distinct(field, ("sigs", "higs"))
        ranked = tools.top_values(field, ("sigs", "higs"))
        distribution = tools.value_distribution(field, ("sigs", "higs"))
        pairs = tools.pairs(
            PairParams(field_concepts=("target_gene", "gene_type"), limit=1),
            ("sigs", "higs"),
        )
        self.assertEqual(3, distinct["count"])
        self.assertEqual("B", ranked["ranked_items"][0]["value"])
        self.assertAlmostEqual(180 / 300, distribution["distribution_items"][0]["share"])
        self.assertEqual(9, pairs["pairs"][0]["count"])

    def test_37_enum_value_search_tight_catalog(self):
        spec = TOOL_SPEC_REGISTRY.require("enum_value_search")
        self.assertEqual("canonicalize uncertain enum label", spec.purpose)
        self.assertIn("exact canonical enum literal", spec.do_not_use_when)

    def test_38_tool_path_mismatch_is_judge_warning_not_rejection(self):
        planned = plan(
            tool="text_field_search",
            params={"field_concept": "phenotypic_result", "query": "LC50"},
        )
        llm = ScriptedLlm([planned], [judge("req:e1")], [answer("req:e1")])
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(),
        ).run("Which records mention LC50 in phenotypic result text?", request_id="req")
        self.assertEqual("answer", result.terminal)
        self.assertEqual(["text_field_search"], [item.tool for item in result.compiled_tool_calls])
        self.assertFalse(any(item.reason_code == "tool_path_mismatch" for item in result.evidence))
        self.assertEqual("effect_numeric_may_fit_better", result.evidence[0].facts["tool_path_warning"])
        self.assertEqual("effect_numeric_may_fit_better", result.rounds[0].tool_path_warnings[0]["warning"])

    def test_39_more_than_two_db_tools_per_task_is_soft_warning(self):
        planned = {
            "tasks": [{"id": "q1", "question": "inspect", "goal": "inspect", "depends_on": []}],
            "tool_intents": [
                {"id": "t1", "task_id": "q1", "tool": "count_records", "argument_intent": {}},
                {"id": "t2", "task_id": "q1", "tool": "count_non_empty_field", "argument_intent": {"field_concept": "target_gene"}},
                {"id": "t3", "task_id": "q1", "tool": "top_values", "argument_intent": {"field_concept": "target_gene"}},
            ],
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm([planned], [judge("req:e3")], [answer("req:e3")])
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(),
        ).run("inspect target genes", request_id="req")
        self.assertEqual(
            ["count_records", "count_non_empty_field", "top_values"],
            [item.tool for item in result.compiled_tool_calls],
        )
        self.assertFalse(any(
            item.reason_code == "dependency_not_ready"
            and item.facts.get("offending_path") == "round.db_tool_limit"
            for item in result.evidence
        ))
        self.assertEqual("t3", result.rounds[0].db_tool_soft_limit_warnings[0]["tool_call_id"])

    def test_40_more_than_six_intents_are_deferred_not_rejected(self):
        intents = [
            {
                "id": f"t{index}",
                "task_id": "q1",
                "tool": "count_non_empty_field",
                "argument_intent": {"field_concept": "target_gene" if index % 2 else "target_pest", "limit": index},
            }
            for index in range(1, 9)
        ]
        planned = {
            "tasks": [{"id": "q1", "question": "inspect", "goal": "inspect", "depends_on": []}],
            "tool_intents": intents,
            "clarification": {"needed": False, "question": "", "reason_code": ""},
        }
        llm = ScriptedLlm(
            [planned],
            [judge(enough=False), judge("req:e8")],
            [answer("req:e8")],
        )
        result = EvidenceWorkflowV16(
            llm_call=llm, catalog=self.catalog, executor=FakeExecutor(), max_rounds=2,
        ).run("inspect many fields", request_id="req")
        self.assertEqual(8, len(result.evidence))
        self.assertFalse(any(item.reason_code == "too_many_intents" for item in result.evidence))
        self.assertEqual(2, result.rounds[0].deferred_intents_count)
        self.assertEqual([], llm.outputs["planner"])


if __name__ == "__main__":
    unittest.main()
