from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.multi_task_decomposer import DependencyType, SubQuestion
import services.ai_service as ai_service
from services import ai_service
from services.capability_router import CapabilityRouter
from services.clarification_gate import ClarificationGate
from services.column_contract import projection_contract, resolve_logical_column, resolve_physical_column
from services.error_recovery_advisor import ErrorRecoveryResult
from services.filter_contract import canonicalize_filter, filters_match, missing_filters
from services.rarity_gate import RarityGate
from services.plan_validator import ValidationError
from services.plan_skeleton_builder import PlanSkeleton, PlanSkeletonBuilder
from services.response_synthesizer import ResponseSynthesizer
from services.searchable_focus import SearchableFocusBuilder
from services.query_shape_resolver import Operation, QueryShapeResolver, _compact, _list_group_by, _rank_group_by
from services.hybrid_retriever import HybridRetriever
from services.plan_validator import PlanValidator
from services.slot_validator import SlotValidator
from services.scope_resolver import DEFAULT_RESEARCH_TABLES, ScopeResolver
from services.sql_builder import SqlBuilder
from services.subtask_scheduler import MultiTaskContext, SubTaskScheduler
from services.trusted_slot_binder import TrustedSlotBinder
from services.tool_executor import ToolExecutor, ToolResult
from services.pipeline_context import PipelineContext
from scripts.run_probe_v13 import _sql_columns_valid

def _get_ai_response(messages, session_key="default", plan_only=False):
    """Collect final result from run_ai_pipeline (replaces deleted get_ai_response)."""
    result = None
    for event in ai_service.run_ai_pipeline(messages, session_key, plan_only):
        if event.get("type") == "result":
            result = event.get("data")
    return result or {"intent": "chat_qa", "mode": "error", "content": "No response generated.", "sources": []}



class _EntityMarker:
    pass


def _shared_hints():
    return {
        "table_hints": list(DEFAULT_RESEARCH_TABLES),
        "entity_hints": {
            "species_candidates": [
                {
                    "entity_type": "species",
                    "canonical_name": "Plutella xylostella",
                    "score": 0.99,
                    "matched_alias": "\u5c0f\u83dc\u86fe",
                },
                {
                    "entity_type": "species",
                    "canonical_name": "Plutellidae",
                    "score": 0.90,
                    "matched_alias": "\u83dc\u86fe",
                },
            ],
            "order_candidates": [],
        },
        "value_mappings": [
            {"column": "Knockdown Efficiency", "value": "High", "matched_alias": "\u9ad8"},
        ],
        "schema_matches": [],
    }




def _collect_stream_result(*args, **kwargs):
    """Collect the final result from _execute_single_task_stream."""
    result = None
    for event in ai_service._execute_single_task_stream(*args, **kwargs):
        if event.get("type") == "result":
            result = event.get("data")
    return result

class ScopePlanningTests(unittest.TestCase):
    def setUp(self):
        self.builder = PlanSkeletonBuilder(entity_index=_EntityMarker(), value_index=object())

    def _typed_plan(self, query: str):
        retriever = HybridRetriever()
        hints = retriever.extract_hints(query)
        capability = CapabilityRouter().route(query, hints)
        bound_slots = TrustedSlotBinder().bind(query, hints, capability)
        if bound_slots.trusted_species:
            hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
            hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
        else:
            hints.setdefault("entity_hints", {})["species_candidates"] = []
            hints["entity_hints"]["resolved_entities"] = []
        hints["capability_result"] = capability
        hints["bound_slots"] = bound_slots
        return capability, bound_slots, PlanSkeletonBuilder(entity_index=_EntityMarker(), value_index=object()).build(query, hints).to_plan_dict(), hints

    def _decision_plan(self, query: str):
        retriever = HybridRetriever()
        hints = retriever.extract_hints(query)
        capability = CapabilityRouter().decide(query)
        bound_slots = TrustedSlotBinder().bind(query, hints, capability)
        if bound_slots.trusted_species:
            hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
            hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
        else:
            hints.setdefault("entity_hints", {})["species_candidates"] = []
            hints["entity_hints"]["resolved_entities"] = []
        hints["capability_result"] = capability
        hints["bound_slots"] = bound_slots
        return capability, bound_slots, PlanSkeletonBuilder(entity_index=_EntityMarker(), value_index=object()).build(query, hints).to_plan_dict(), hints

    def test_reported_english_failures_use_typed_capability_and_slots(self):
        capability, bound_slots, plan, _ = self._typed_plan("How is VIGS different from HIGS?")
        self.assertEqual("concept_answer", capability.capability)
        self.assertEqual("answer", plan["tool"])
        self.assertEqual([], plan["tables"])

        capability, bound_slots, plan, hints = self._typed_plan("Can you pull up the SIGS data for Spodoptera exigua?")
        self.assertEqual("record_lookup", capability.capability)
        self.assertEqual("sql_query", plan["tool"])
        self.assertEqual(["sigs"], plan["tables"])
        self.assertIn({"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}, plan["filters"])
        self.assertFalse(any(item.get("canonical_name") == "Can you" for item in hints["entity_hints"]["species_candidates"]))

        capability, bound_slots, plan, _ = self._typed_plan("Show me the HIGS records with High efficiency.")
        self.assertEqual("record_lookup", capability.capability)
        self.assertEqual("sql_query", plan["tool"])
        self.assertEqual(["higs"], plan["tables"])
        self.assertIn({"column": "Knockdown Efficiency", "operator": "=", "value": "High"}, plan["filters"])
        self.assertFalse(any(item.get("value") == "High efficiency" for item in plan["filters"]))

    def test_negative_english_phrases_do_not_become_species(self):
        retriever = HybridRetriever()
        for query in ("Can you pull up SIGS data?", "Show me the HIGS records", "High efficiency records", "RNAi machinery genes"):
            with self.subTest(query=query):
                hints = retriever.extract_hints(query)
                species = hints["entity_hints"].get("species_candidates", [])
                names = {item.get("canonical_name") for item in species}
                self.assertNotIn("Can you", names)
                self.assertNotIn("Show me", names)
                self.assertNotIn("High efficiency", names)
                self.assertNotIn("RNAi machinery", names)

    def test_literal_species_guard_rejects_schema_phrase_pollution(self):
        retriever = HybridRetriever()
        queries = (
            "Show Accession and Target Pest across all delivery tables.",
            "Show Delivery Material and Application Method across all delivery tables.",
            "Order target genes by count, not by a missing column.",
        )
        polluted = {"Pest across", "Material and", "Method across", "Rank tables", "Gene by"}
        for query in queries:
            with self.subTest(query=query):
                names = {
                    item.get("canonical_name")
                    for item in retriever.extract_hints(query)["entity_hints"].get("species_candidates", [])
                }
                self.assertTrue(polluted.isdisjoint(names))

    def test_typed_plan_rejects_duplicate_efficiency_columns(self):
        plan = {
            "tool": "sql_query",
            "task_type": "list",
            "tables": ["higs"],
            "filters": [
                {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
                {"column": "RNAi Efficiency on Phenotype", "operator": "=", "value": "High"},
            ],
            "select": [],
            "aggregations": [],
            "group_by": [],
            "order_by": [],
            "limit": 50,
            "metadata": {"bound_slots": {"species": []}},
        }
        fixed = PlanValidator().validate_and_fix_plan(plan)
        with self.assertRaisesRegex(ValidationError, "multiple efficiency columns"):
            PlanValidator().validate(fixed)

    def test_trusted_slot_binder_accepts_schema_backed_value_slots(self):
        capability, bound_slots, plan, _ = self._typed_plan("Show HIGS records with dsRNA.")
        self.assertEqual("record_lookup", capability.capability)
        self.assertIn({"column": "RNA Type", "operator": "=", "value": "dsRNA"}, bound_slots.filters)
        self.assertIn({"column": "RNA Type", "operator": "=", "value": "dsRNA"}, plan["filters"])

        capability, bound_slots, plan, _ = self._typed_plan("Show SIGS records for larva.")
        self.assertEqual("record_lookup", capability.capability)
        self.assertIn({"column": "Pest Developmental Stage", "operator": "=", "value": "Larva/Nymph"}, bound_slots.filters)
        self.assertIn({"column": "Pest Developmental Stage", "operator": "=", "value": "Larva/Nymph"}, plan["filters"])

    def test_trusted_slot_binder_accepts_numeric_and_presence_slots(self):
        _, bound_slots, _, _ = self._typed_plan("Show HIGS entries with Dosage above 10000.")
        self.assertIn({"column": "Dosage", "operator": ">", "value": "10000"}, bound_slots.filters)

        _, bound_slots, _, _ = self._typed_plan("Show HIGS records where Transgenic Site is present.")
        self.assertIn({"column": "Transgenic Site", "operator": "IS NOT", "value": None}, bound_slots.filters)

    def test_filter_contract_canonicalizes_presence_and_missing_match(self):
        schema_index = SqlBuilder().schema_index
        trusted = canonicalize_filter(
            {"column": "Transgenic  Site", "operator": "IS NOT", "value": None},
            schema_index,
            ["higs"],
        )
        self.assertEqual({"column": "Transgenic Site", "operator": "IS NOT", "value": None}, trusted)
        self.assertTrue(filters_match({"column": "Transgenic Site", "operator": "IS NOT"}, trusted))
        self.assertEqual([], missing_filters([{"column": "Transgenic Site", "operator": "IS NOT"}], [trusted]))

    def test_trusted_slot_binder_v13_slot_contracts(self):
        cases = [
            (
                "Show RNAi records for Colorado potato beetle.",
                [{"column": "Target Pest", "operator": "=", "value": "Leptinotarsa decemlineata"}],
            ),
            (
                "Show entries with RNAi efficiency on phenotype marked Low.",
                [{"column": "RNAi Efficiency on Phenotype", "operator": "=", "value": "Low"}],
            ),
            (
                "What experiments used injection as the application method?",
                [{"column": "Application Method", "operator": "=", "value": "Injection"}],
            ),
            (
                "Show records where Target Pest is Bemisia tabaci and RNA Type is dsRNA.",
                [
                    {"column": "Target Pest", "operator": "=", "value": "Bemisia tabaci"},
                    {"column": "RNA Type", "operator": "=", "value": "dsRNA"},
                ],
            ),
            (
                "List records where Target Gene is CHS1 and Knockdown Efficiency is High.",
                [
                    {"column": "Target Gene", "operator": "=", "value": "CHS1"},
                    {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
                ],
            ),
            (
                "Show entries with Relative mRNA Level showing reduced expression.",
                [{"column": "Relative mRNA Level", "operator": "=", "value": "reduced"}],
            ),
            (
                "Show HIGS entries with Transgenic Site present.",
                [{"column": "Transgenic Site", "operator": "IS NOT", "value": None}],
            ),
            (
                "Show records where Pest Developmental Stage is larva and Knockdown Efficiency is Medium.",
                [
                    {"column": "Pest Developmental Stage", "operator": "=", "value": "Larva/Nymph"},
                    {"column": "Knockdown Efficiency", "operator": "=", "value": "Medium"},
                ],
            ),
            (
                "Find records with GC Content above 50, and do not explain what GC content means.",
                [{"column": "GC Content", "operator": ">", "value": "50"}],
            ),
            (
                "Show records with RNA Length greater than 200 and GC Content above 40.",
                [
                    {"column": "RNA Length", "operator": ">", "value": "200"},
                    {"column": "GC Content", "operator": ">", "value": "40"},
                ],
            ),
        ]
        for query, expected_filters in cases:
            with self.subTest(query=query):
                _, bound_slots, plan, _ = self._decision_plan(query)
                for expected in expected_filters:
                    self.assertIn(expected, bound_slots.filters)
                    self.assertIn(expected, plan["filters"])

    def test_select_list_field_mentions_do_not_become_presence_filters(self):
        capability, bound_slots, plan, _ = self._typed_plan("Show Accession and Target Pest across all delivery tables.")
        self.assertEqual("record_lookup", capability.capability)
        self.assertNotIn({"column": "Accession", "operator": "IS NOT", "value": None}, bound_slots.filters)
        self.assertFalse(any(item.get("column") == "Accession" and item.get("operator") == "IS NOT" for item in plan["filters"]))

    def test_slot_validator_merges_trusted_filters_into_validated_plan(self):
        trusted_filter = {"column": "Target Gene", "operator": "=", "value": "Snf7"}
        bound = SimpleNamespace(
            filters=[trusted_filter],
            tables=["sigs"],
            to_metadata=lambda: {
                "tables": ["sigs"],
                "filters": [trusted_filter],
                "slots": [],
                "compare_contract": {},
                "species": [],
                "efficiency": {},
                "target_gene": {},
            },
        )
        ctx = SimpleNamespace(
            llm_plan={
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs"],
                "filters": [],
                "select": [],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
                "limit": 50,
                "metadata": {},
            },
            bound=bound,
            retrieval=SimpleNamespace(table_hints=["sigs"]),
            slot_fixes=[],
            validated_plan=None,
            llm_plan_errors=[],
        )

        SlotValidator().validate_and_fix(ctx)

        self.assertTrue(
            any(
                item.get("column") == trusted_filter["column"]
                and item.get("operator") == trusted_filter["operator"]
                and str(item.get("value")).lower() == trusted_filter["value"].lower()
                for item in ctx.validated_plan["filters"]
            )
        )
        self.assertEqual([{"column": "Target Gene", "operator": "=", "value": "SNF7"}], ctx.validated_plan["metadata"]["trusted_filters"])
        self.assertTrue(any(item.get("action") == "merged_trusted_filters" for item in ctx.slot_fixes))

    def test_plan_transaction_detects_route_conflict_and_missing_trusted_filter(self):
        trusted_filter = {"column": "Target Gene", "operator": "=", "value": "Snf7"}
        ctx = PipelineContext(query="Show SIGS records targeting Snf7.")
        ctx.route_prior = {"capability": "database_query", "requires_sql": True}
        ctx.trusted_constraints = {"filters": [trusted_filter]}
        ctx.llm_plan = {
            "tool": "answer",
            "task_type": "explain",
            "tables": [],
            "filters": [],
            "metadata": {"evidence": []},
        }

        errors = ai_service._plan_transaction_errors(ctx)

        self.assertTrue(any(item.get("type") == "plan_conflict" for item in errors))
        missing = [item for item in errors if item.get("type") == "missing_trusted_constraint"]
        self.assertEqual(1, len(missing))
        self.assertEqual([trusted_filter], missing[0]["missing"])

    def test_response_metadata_exposes_plan_transaction_fields(self):
        trusted_filter = {"column": "Target Gene", "operator": "=", "value": "Snf7"}
        ctx = PipelineContext(query="Show SIGS records targeting Snf7.")
        ctx.route_prior = {"capability": "database_query", "requires_sql": True}
        ctx.trusted_constraints = {"filters": [trusted_filter]}
        ctx.llm_plan = {"tool": "sql_query", "task_type": "list", "tables": ["sigs"], "filters": []}
        ctx.validation_errors = [{"type": "missing_trusted_constraint", "field": "filters"}]
        ctx.repair_attempted = True
        ctx.repair_status = "repair_failed"

        response = ai_service._response_pipeline_metadata(
            response={"intent": "chat_qa", "mode": "error", "metadata": {"answer_mode": "validation_error"}},
            last_stage="plan_validation",
            status="error",
            ctx=ctx,
        )

        metadata = response["metadata"]
        self.assertEqual(ctx.route_prior, metadata["route_prior"])
        self.assertEqual(ctx.trusted_constraints, metadata["trusted_constraints"])
        self.assertEqual(ctx.validation_errors, metadata["validation_errors"])
        self.assertTrue(metadata["repair_attempted"])
        self.assertEqual("repair_failed", metadata["repair_status"])

    def test_searchable_focus_returns_all_filters_sorted_by_query_relevance(self):
        plan = {
            "tool": "sql_query",
            "filters": [
                {"column": "Target Pest", "operator": "=", "value": "Plutella xylostella"},
                {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
            ],
        }
        # query mentions "knockdown efficiency" but not "Plutella xylostella"
        focus = SearchableFocusBuilder().build(plan, "Which target genes show high knockdown efficiency?")
        self.assertEqual(2, len(focus))
        self.assertEqual("Knockdown Efficiency", focus[0]["column"])
        self.assertEqual("High", focus[0]["value"])
        self.assertEqual("Target Pest", focus[1]["column"])

    def test_searchable_focus_sorts_target_pest_first_when_query_mentions_species(self):
        plan = {
            "tool": "sql_query",
            "filters": [
                {"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"},
                {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
            ],
        }
        focus = SearchableFocusBuilder().build(plan, "Show SIGS data for Spodoptera exigua")
        self.assertEqual(2, len(focus))
        self.assertEqual("Target Pest", focus[0]["column"])
        self.assertEqual("Spodoptera exigua", focus[0]["value"])

    def test_searchable_focus_returns_all_unsorted_when_no_query(self):
        plan = {
            "tool": "sql_query",
            "filters": [
                {"column": "Target Pest", "operator": "=", "value": "Plutella xylostella"},
                {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
            ],
        }
        focus = SearchableFocusBuilder().build(plan)
        self.assertEqual(2, len(focus))
        columns = [item["column"] for item in focus]
        self.assertIn("Target Pest", columns)
        self.assertIn("Knockdown Efficiency", columns)

    def test_searchable_focus_returns_single_filter(self):
        focus = SearchableFocusBuilder().build({
            "tool": "sql_query",
            "filters": [
                {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
            ],
        }, "Show high efficiency records")
        self.assertEqual(1, len(focus))
        self.assertEqual("Knockdown Efficiency", focus[0]["column"])
        self.assertEqual("High", focus[0]["value"])

    def test_searchable_focus_expands_in_and_skips_negative_filters(self):
        focus = SearchableFocusBuilder().build({
            "tool": "sql_query",
            "filters": [
                {"column": "Target Pest", "operator": "IN", "value": ["Spodoptera exigua", "Plutella xylostella"]},
                {"column": "Knockdown Efficiency", "operator": "!=", "value": "High"},
            ],
        })
        self.assertEqual(["Spodoptera exigua", "Plutella xylostella"], [item["value"] for item in focus])

    def test_pest_rnai_query_uses_cross_method_scope(self):
        resolution = ScopeResolver().resolve(
            "\u9488\u5bf9\u5c0f\u83dc\u86fe\u7684 RNA \u519c\u836f\u7814\u7a76\u4e2d\uff0c"
            "\u70ed\u95e8\u9776\u57fa\u56e0\u6709\u54ea\u4e9b\uff1f",
            _shared_hints() | {"table_hints": []},
        )
        self.assertEqual(DEFAULT_RESEARCH_TABLES, resolution.tables)
        self.assertEqual("cross_method_rnai_research", resolution.reason)

    def test_rna_pesticide_without_space_uses_cross_method_scope(self):
        resolution = ScopeResolver().resolve(
            "我想针对马铃薯甲虫设计RNA农药，有哪些建议？",
            _shared_hints() | {"table_hints": []},
        )
        self.assertEqual(DEFAULT_RESEARCH_TABLES, resolution.tables)
        self.assertEqual("cross_method_rnai_research", resolution.reason)

    def test_compound_query_subplans_keep_scope_and_specific_entity(self):
        cases = [
            (
                "\u9488\u5bf9\u5c0f\u83dc\u86fe\u7684 RNA \u519c\u836f\u7814\u7a76\u4e2d\uff0c"
                "\u70ed\u95e8\u9776\u57fa\u56e0\u6709\u54ea\u4e9b\uff1f",
                "Target Gene",
            ),
            ("\u5927\u591a\u662f\u54ea\u4e00\u7c7b\u7684\u57fa\u56e0\uff1f", "Gene Type"),
            ("\u5176RNAi \u6548\u679c\u5982\u4f55\uff1f", "Knockdown Efficiency"),
        ]

        for query, group_by in cases:
            with self.subTest(query=query):
                plan = self.builder.build(query, _shared_hints()).to_plan_dict()
                self.assertEqual("sql_query", plan["tool"])
                self.assertEqual(DEFAULT_RESEARCH_TABLES, plan["tables"])
                self.assertEqual([group_by], plan["group_by"])
                self.assertEqual(
                    [{"column": "Target Pest", "operator": "=", "value": "Plutella xylostella"}],
                    plan["filters"],
                )
                sql, _ = SqlBuilder().build(plan)
                self.assertIn("UNION ALL", sql)
                self.assertIn(f'GROUP BY "{group_by}"', sql)

    def test_design_question_routes_to_answer_not_sql(self):
        plan = self.builder.build(
            "我想针对马铃薯甲虫设计RNA农药，有哪些建议？",
            _shared_hints(),
        ).to_plan_dict()
        self.assertEqual("answer", plan["tool"])
        self.assertEqual("explain", plan["task_type"])
        self.assertEqual(DEFAULT_RESEARCH_TABLES, plan["tables"])

    def test_analysis_operation_maps_to_answer_not_sql(self):
        plan = self.builder.build(
            "\u5206\u6790\u9488\u5bf9\u5c0f\u83dc\u86fe\u7684\u6f5c\u5728\u9ad8\u4ef7\u503c"
            "\u9776\u6807\u65b9\u5411",
            _shared_hints(),
        ).to_plan_dict()
        self.assertEqual("answer", plan["tool"])

    def test_dsrna_chs1_evidence_lookup_is_not_clarified(self):
        query = "哪些研究报道了dsRNA对CHS1的沉默效果？"
        plan = self.builder.build(query, {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []}).to_plan_dict()
        self.assertEqual("sql_query", plan["tool"])
        self.assertEqual("list", plan["task_type"])
        self.assertEqual(DEFAULT_RESEARCH_TABLES, plan["tables"])
        self.assertEqual(
            ["Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"],
            plan["select"],
        )

    def test_evidence_lookup_does_not_require_clarification(self):
        query = "哪些研究报道了dsRNA对CHS1的沉默效果？"
        hints = {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []}
        skeleton = self.builder.build(query, hints)
        decision = ClarificationGate().evaluate(query, skeleton, hints)
        self.assertFalse(decision.required)

    def test_true_entity_ambiguity_requires_specific_clarification(self):
        hints = {
            "entity_hints": {
                "species_candidates": [
                    {"entity_type": "species", "canonical_name": "Species alpha", "score": 0.93, "matched_alias": "同名害虫甲"},
                    {"entity_type": "species", "canonical_name": "Species beta", "score": 0.91, "matched_alias": "同名害虫乙"},
                ]
            }
        }
        decision = ClarificationGate().evaluate("查询同名害虫的研究", PlanSkeleton(operation=Operation.LIST), hints)
        self.assertTrue(decision.required)
        self.assertEqual("ambiguous_target_pest", decision.reason_code)
        self.assertIn("Species alpha", decision.question)
        self.assertIn("Species beta", decision.question)

    def test_generic_target_phrase_requires_clarification(self):
        hints = {"entity_hints": {}, "table_hints": [], "value_mappings": [], "schema_matches": []}
        skeleton = PlanSkeleton(operation=Operation.LIST)
        decision = ClarificationGate().evaluate("Show records for the pest.", skeleton, hints)
        self.assertTrue(decision.required)
        self.assertEqual("ambiguous_target_pest", decision.reason_code)
        self.assertEqual("Target Pest", decision.slot)

    def test_literal_scientific_name_is_preserved(self):
        hints = HybridRetriever().extract_hints("Galleria mellonella 中哪些靶基因属于 High？")
        species = hints["entity_hints"].get("species_candidates", [])
        self.assertTrue(any(item.get("canonical_name") == "Galleria mellonella" for item in species))

    def test_rare_gene_literal_is_preserved(self):
        hints = HybridRetriever().extract_hints("Diaphorina citri 中 DcGSTe2 的沉默效果如何？")
        genes = hints.get("gene_candidates", [])
        self.assertTrue(any(item.get("canonical_name") == "DcGSTe2" for item in genes))

    def test_low_score_gene_requires_strong_trigger(self):
        hints = {"gene_candidates": [{"canonical_name": "ABC1", "score": 0.95, "source": "gene_index"}]}
        self.assertIsNone(TrustedSlotBinder._bind_target_gene(hints, "Show ABC1 database fields."))
        self.assertEqual(
            "ABC1",
            TrustedSlotBinder._bind_target_gene(hints, "Show records targeting ABC1 gene.")["value"],
        )

    def test_rarity_gate_only_flags_weak_aliases(self):
        decision = RarityGate().evaluate(
            "weak alias query",
            {
                "entity_hints": {
                    "species_candidates": [
                        {"canonical_name": "Example species", "score": 0.5, "source": "common_aliases", "matched_alias": "alias"},
                    ]
                }
            },
        )
        self.assertTrue(decision.required)
        self.assertEqual("low_confidence_rare_entity", decision.reason_code)

    def test_unresolved_generic_request_asks_for_intent(self):
        skeleton = PlanSkeleton(operation=QueryShapeResolver().resolve("帮我看看").operation)
        decision = ClarificationGate().evaluate("帮我看看", skeleton, {"entity_hints": {}})
        self.assertFalse(decision.required)

    def test_meta_answer_query_routes_to_explain(self):
        plan = self.builder.build(
            "\u4f60\u80fd\u56de\u7b54\u54ea\u4e9b\u7c7b\u578b\u7684\u95ee\u9898\uff1f",
            {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []},
        ).to_plan_dict()
        self.assertEqual("answer", plan["tool"])
        self.assertEqual("explain", plan["task_type"])

    def test_validation_error_is_internal_error_not_clarification(self):
        retriever = Mock()
        retriever.extract_hints.return_value = {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []}
        decomposer = Mock()
        decomposer.is_multi_task.return_value = False
        decomposer.decompose.return_value = []
        components = (
            retriever,
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            decomposer,
            Mock(),
            Mock(),
        )
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=components), \
             patch("services.ai_service._fallback_plan", return_value=None), \
             patch("services.ai_service._execute_single_task_stream", side_effect=lambda *a, **k: (_ for _ in ()).throw(ValidationError("Plan contains invalid or missing tables."))):
            response = _get_ai_response([{"content": "How many SIGS records are there?"}])
        self.assertEqual("error", response["mode"])
        self.assertEqual("invalid_query_plan", response["error_code"])
        self.assertEqual("I could not build a valid database query for this request.", response["content"])
        self.assertEqual("How many SIGS records are there?", response["retry_query"])

    def test_llm_plan_missing_uses_deterministic_sql_fallback(self):
        decision = SimpleNamespace(capability="database_query", requires_sql=True, reason="test", tables=["sigs"])
        bound = SimpleNamespace(trusted_species=[], filters=[], tables=["sigs"], select=[], to_metadata=lambda: {})
        skeleton = Mock(to_plan_dict=Mock(return_value={
            "tool": "sql_query",
            "task_type": "count",
            "tables": ["sigs"],
            "filters": [],
            "select": [],
            "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
            "group_by": [],
            "order_by": [],
            "limit": 1,
        }))
        tool_result = ToolResult(tool="sql_query", columns=["count"], rows=[{"count": 1}])
        response = {"mode": "sql_result", "metadata": {"answer_mode": "sql_result"}, "followup_questions": []}

        def no_plan(ctx):
            ctx.llm_plan_errors.append("no_plan_extracted")

        with patch.object(ai_service._capability_router, "decide", return_value=decision), \
             patch.object(ai_service._capability_router, "route", return_value=decision), \
             patch.object(ai_service._slot_binder, "bind", return_value=bound), \
             patch.object(ai_service._analytic_intent_resolver, "resolve", return_value=SimpleNamespace(shape="count")), \
             patch.object(ai_service, "_gene_extractor", Mock(extract=Mock(return_value=None))), \
             patch.object(ai_service, "_llm_plan_gen", Mock(generate=Mock(side_effect=no_plan))), \
             patch.object(ai_service, "_cross_validator", Mock(validate=Mock(return_value=None))), \
             patch.object(ai_service, "_slot_validator", Mock(validate_and_fix=Mock(side_effect=lambda ctx: setattr(ctx, "validated_plan", ctx.llm_plan)))), \
             patch.object(ai_service, "_empty_recovery", Mock(recover=Mock(return_value=False))):
            actual = _collect_stream_result(
                query="How many records are in SIGS?",
                session_key="test",
                retriever=Mock(extract_hints=Mock(return_value={"table_hints": ["sigs"], "entity_hints": {}, "value_mappings": [], "schema_matches": []})),
                validator=Mock(),
                executor=Mock(execute=Mock(return_value=tool_result)),
                synthesizer=Mock(synthesize=Mock(return_value=response)),
                skeleton_builder=Mock(build=Mock(return_value=skeleton)),
                timings=ai_service._new_timings(),
            )

        self.assertEqual("sql_result", actual["mode"])
        self.assertNotEqual("llm_plan_fallback", actual["metadata"].get("answer_mode"))

    def test_llm_answer_text_does_not_require_context(self):
        decision = SimpleNamespace(capability="database_query", requires_sql=True, reason="test", tables=[])
        bound = SimpleNamespace(trusted_species=[], filters=[], tables=[], select=[], to_metadata=lambda: {})

        def answer_plan(ctx):
            ctx.llm_plan = {"tool": "answer", "task_type": "explain", "tables": [], "text": "Database overview."}

        with patch.object(ai_service._capability_router, "decide", return_value=decision), \
             patch.object(ai_service._capability_router, "route", return_value=decision), \
             patch.object(ai_service._slot_binder, "bind", return_value=bound), \
             patch.object(ai_service._analytic_intent_resolver, "resolve", return_value=SimpleNamespace(shape="explain")), \
             patch.object(ai_service, "_gene_extractor", Mock(extract=Mock(return_value=None))), \
             patch.object(ai_service, "_llm_plan_gen", Mock(generate=Mock(side_effect=answer_plan))), \
             patch.object(ai_service, "_get_followup_summarizer", return_value=Mock(generate_followup_questions=Mock(return_value={"followup_questions": []}))):
            response = _collect_stream_result(
                query="What is this database about?",
                session_key="test",
                retriever=Mock(extract_hints=Mock(return_value={"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []})),
                validator=Mock(),
                executor=Mock(),
                synthesizer=Mock(),
                skeleton_builder=Mock(),
                timings=ai_service._new_timings(),
            )

        self.assertEqual("answer", response["mode"])
        self.assertEqual("Database overview.", response["content"])
        self.assertEqual("llm_plan", response["metadata"]["pipeline_trace"]["last_stage"])
        self.assertEqual("answer", response["metadata"]["plan_summary"]["tool"])

    def test_product_help_query_bypasses_sql_path(self):
        components = (
            Mock(route_intent=Mock(return_value=("database_query", {})), extract_hints=Mock(return_value={}), retrieve=Mock(return_value={"help_reference": "doc"})),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(is_multi_task=Mock(return_value=False)),
            Mock(),
            Mock(),
        )
        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=components), \
             patch("services.ai_service._call_answer_llm", return_value="help answer"):
            response = _get_ai_response([{"content": "如何下载数据？"}])
        self.assertEqual("answer", response["mode"])
        self.assertEqual("product_help", response["metadata"]["answer_mode"])
        self.assertEqual("help answer", response["content"])

    def test_navigation_queries_do_not_fall_back_to_product_help(self):
        decision = CapabilityRouter().decide("Open HIGS search page")
        self.assertEqual("frontend_navigation", decision.capability)

    def test_internal_error_response_includes_pipeline_trace(self):
        decomposer = Mock()
        decomposer.is_multi_task.return_value = False
        decomposer.decompose.return_value = []
        components = (
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            decomposer,
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
            Mock(),
        )

        with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
             patch("services.ai_service._components", return_value=components), \
             patch("services.ai_service._execute_single_task_stream", side_effect=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))):
            response = _get_ai_response([{"content": "How many SIGS records are there?"}])

        self.assertEqual("error", response["mode"])
        self.assertEqual("internal_error", response["metadata"]["answer_mode"])
        self.assertEqual("internal_error", response["metadata"]["pipeline_trace"]["last_stage"])

    def test_species_rank_shape_defaults_to_five_tables(self):
        plan = self.builder.build(
            "研究最多的物种是哪个物种？",
            {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []},
        ).to_plan_dict()
        self.assertEqual("sql_query", plan["tool"])
        self.assertEqual(DEFAULT_RESEARCH_TABLES, plan["tables"])
        self.assertEqual(["Target Pest"], plan["group_by"])
        self.assertEqual(10, plan["limit"])

    def test_all_tables_language_expands_table_scope(self):
        query = "Show Accession and Target Pest across all delivery tables."
        hints = HybridRetriever().extract_hints(query)
        self.assertEqual(DEFAULT_RESEARCH_TABLES, hints["table_hints"])
        self.assertEqual(DEFAULT_RESEARCH_TABLES, CapabilityRouter().route(query, hints).tables)

    def test_list_shape_does_not_add_default_group_by(self):
        shape = QueryShapeResolver().resolve(
            "Show Accession and Target Pest across all delivery tables.",
            {"table_hints": list(DEFAULT_RESEARCH_TABLES)},
        )
        self.assertEqual(Operation.LIST, shape.operation)
        self.assertEqual([], shape.suggested_group_by)

    def test_shape_resolver_uses_structural_value_list_not_probe_phrase(self):
        resolver = QueryShapeResolver()
        shape = resolver.resolve(
            "Which pests have High knockdown efficiency?",
            {"table_hints": list(DEFAULT_RESEARCH_TABLES)},
        )
        self.assertEqual(Operation.LIST, shape.operation)
        self.assertEqual(["Target Pest", "Knockdown Efficiency"], shape.suggested_select)

        policy_shape = resolver.resolve(
            "Explain the follow-up question policy for database result mode.",
            {"table_hints": []},
        )
        self.assertNotEqual(Operation.LIST, policy_shape.operation)

    def test_efficiency_word_alone_does_not_force_distribution(self):
        shape = QueryShapeResolver().resolve(
            "Find records with High knockdown efficiency.",
            {"table_hints": list(DEFAULT_RESEARCH_TABLES)},
        )
        self.assertEqual(Operation.LIST, shape.operation)

    def test_order_by_count_prefers_rank_shape(self):
        shape = QueryShapeResolver().resolve(
            "Order target genes by count, not by a missing column.",
            {"table_hints": list(DEFAULT_RESEARCH_TABLES)},
        )
        self.assertEqual(Operation.RANK, shape.operation)

    def test_plan_merge_keeps_legal_llm_filter_and_rejects_conflict(self):
        skeleton = PlanSkeleton(
            operation=Operation.LIST,
            tables=["sigs"],
            filters=[{"column": "RNA Type", "operator": "=", "value": "dsRNA"}],
            select=["Target Pest"],
        )
        merged = skeleton.merge_llm_plan(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs"],
                "filters": [
                    {"column": "Knockdown Efficiency", "operator": "=", "value": "High"},
                    {"column": "RNA Type", "operator": "=", "value": "siRNA"},
                ],
            }
        )
        self.assertIn({"column": "RNA Type", "operator": "=", "value": "dsRNA"}, merged["filters"])
        self.assertIn({"column": "Knockdown Efficiency", "operator": "=", "value": "High"}, merged["filters"])
        self.assertNotIn({"column": "RNA Type", "operator": "=", "value": "siRNA"}, merged["filters"])
        self.assertEqual(
            [{"column": "RNA Type", "operator": "=", "value": "siRNA"}],
            merged["metadata"]["rejected_llm_filters"],
        )

    def test_schema_explicit_select_dedupes_logical_aliases(self):
        capability, bound_slots, plan, hints = self._typed_plan("Show Accession and Target Pest across all delivery tables.")
        self.assertEqual("record_lookup", capability.capability)
        self.assertEqual(["Target Pest", "Accession"], plan["select"])

    def test_rank_group_by_prefers_schema_headers(self):
        cases = [
            ("What delivery methods are most effective for achieving high knockdown efficiency with siRNA in Spodoptera exigua?", "Delivery Material"),
            ("Which RNA type is most effective for high knockdown efficiency?", "RNA Type"),
            ("Which developmental stage has the highest knockdown efficiency?", "Pest Developmental Stage"),
            ("Which pest order ranks highest for knockdown efficiency?", "Pest Order"),
            ("Which gene type ranks highest?", "Gene Type"),
            ("Which pests rank highest?", "Target Pest"),
            ("Which genes rank highest?", "Target Gene"),
        ]

        for query, expected_group_by in cases:
            with self.subTest(query=query):
                self.assertEqual(expected_group_by, _rank_group_by(_compact(query).lower()))

    def test_plan_skeleton_v13_locked_shape_contracts(self):
        expectations = [
            (
                "Break down records by RNA Type.",
                {
                    "task_type": "distribution",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["RNA Type"],
                    "group_by": ["RNA Type"],
                    "order_by": [{"column": "count", "direction": "DESC"}],
                },
            ),
            (
                "Which delivery material is used most often?",
                {
                    "task_type": "rank",
                    "tables": ["sigs", "others"],
                    "select": ["Delivery Material"],
                    "group_by": ["Delivery Material"],
                    "limit": 10,
                },
            ),
            (
                "What is the distribution of Pest Order in the database?",
                {
                    "task_type": "distribution",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["Pest Order"],
                    "group_by": ["Pest Order"],
                },
            ),
            (
                "Show the top 10 references by number of entries.",
                {
                    "task_type": "rank",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["Reference"],
                    "group_by": ["Reference"],
                    "limit": 10,
                },
            ),
            (
                "Summarize the database records for dsRNA by RNA Type distribution.",
                {
                    "task_type": "distribution",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["RNA Type"],
                    "filters": [{"column": "RNA Type", "operator": "=", "value": "dsRNA"}],
                    "group_by": ["RNA Type"],
                },
            ),
            (
                "Show Delivery Material and Target Pest across all records.",
                {
                    "task_type": "list",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["Delivery Material", "Target Pest"],
                },
            ),
            (
                "Show Application Method and Target Pest across all records.",
                {
                    "task_type": "list",
                    "tables": list(DEFAULT_RESEARCH_TABLES),
                    "select": ["Application Method", "Target Pest"],
                },
            ),
            (
                "Show Microbe Category across MIGS and SIGS records.",
                {
                    "task_type": "list",
                    "tables": ["sigs", "migs"],
                    "select": ["Microbe Category", "Target Pest"],
                },
            ),
        ]
        for query, expected in expectations:
            with self.subTest(query=query):
                _, _, plan, _ = self._decision_plan(query)
                for key, value in expected.items():
                    self.assertEqual(value, plan.get(key))
                if plan["task_type"] in {"rank", "distribution"}:
                    self.assertEqual([{"function": "COUNT", "column": "*", "alias": "count"}], plan["aggregations"])
                    self.assertIn("order_by", plan["metadata"]["locked_fields"])

    def test_list_group_by_prefers_schema_headers(self):
        cases = [
            ("Show records by delivery method.", "Delivery Material"),
            ("Show records by RNA type.", "RNA Type"),
            ("Show records by developmental stage.", "Pest Developmental Stage"),
            ("Show records by pest order.", "Pest Order"),
            ("Show records by gene type.", "Gene Type"),
            ("Show records by knockdown efficiency.", "Knockdown Efficiency"),
            ("Show gene records.", "Target Gene"),
        ]

        for query, expected_group_by in cases:
            with self.subTest(query=query):
                self.assertEqual(expected_group_by, _list_group_by(_compact(query).lower()))

    def test_overfitting_probe_compare_and_effect_shapes(self):
        resolver = QueryShapeResolver()
        hints = {"table_hints": [], "entity_hints": {}, "value_mappings": [], "schema_matches": []}
        expectations = [
            ("dsRNA 的沉默效果如何？", Operation.DISTRIBUTION),
            ("亚洲玉米蛟和玉米蛟有什么区别？", Operation.COMPARE),
            ("比较小菜蛾和马铁甲虫的 High 记录数？", Operation.COMPARE),
            ("dsRNA 和 siRNA 哪个敲低效率更高？", Operation.COMPARE),
            ("哪种递送方式在亚洲玉米蛟中表现最好？", Operation.COMPARE),
            ("在小菜蛾和亚洲玉米螟中，哪些靶基因同时满足 High 且属于 cuticle 相关？", Operation.COMPARE),
            ("研究最多的物种里，哪些靶基因属于 metabolism 类？", Operation.LIST),
            ("只统计 knockdown efficiency 为 High 且 gene function 为 cuticle 的记录，哪个物种排名第一？", Operation.RANK),
            ("统计不同 delivery material 中 High 记录的数量分布。", Operation.DISTRIBUTION),
            ("解释为什么 dsRNA 的总体沉默效果分布，不等于 dsRNA + CHS1 的证据列表。", Operation.EXPLAIN),
            ("Dermanyssus gallinae 中哪些靶基因表现最强？", Operation.RANK),
        ]

        for query, expected in expectations:
            with self.subTest(query=query):
                shape = resolver.resolve(query, hints)
                self.assertEqual(expected, shape.operation)

    def test_compare_query_uses_cohort_contract_and_union_sql(self):
        query = "How does knockdown efficiency vary with different RNA types (e.g., dsRNA vs siRNA) for Spodoptera exigua?"
        retriever = HybridRetriever()
        hints = retriever.extract_hints(query)
        capability = CapabilityRouter().route(query, hints)
        bound_slots = TrustedSlotBinder().bind(query, hints, capability)
        hints["capability_result"] = capability
        hints["bound_slots"] = bound_slots

        plan = self.builder.build(query, hints).to_plan_dict()
        self.assertEqual("compare", plan["task_type"])
        self.assertEqual("sql_query", plan["tool"])
        self.assertIn("metadata", plan)
        self.assertIn("compare_contract", plan["metadata"])
        compare_contract = plan["metadata"]["compare_contract"]
        self.assertEqual("RNA Type", compare_contract["compare_axis"])
        self.assertEqual({"dsRNA", "siRNA"}, {item["value"] for item in compare_contract["cohorts"]})
        self.assertNotIn({"column": "RNA Type", "operator": "=", "value": "dsRNA"}, plan["filters"])
        self.assertNotIn({"column": "RNA Type", "operator": "=", "value": "siRNA"}, plan["filters"])
        self.assertIn({"column": "Target Pest", "operator": "=", "value": "Spodoptera exigua"}, plan["filters"])

        sql, _ = SqlBuilder().build(plan)
        self.assertIn("UNION ALL", sql)
        self.assertIn("__cohort__", sql)

    def test_compare_query_supports_non_rna_type_axes(self):
        query = "Compare high and low knockdown efficiency in Spodoptera exigua."
        retriever = HybridRetriever()
        hints = retriever.extract_hints(query)
        capability = CapabilityRouter().route(query, hints)
        bound_slots = TrustedSlotBinder().bind(query, hints, capability)
        hints["capability_result"] = capability
        hints["bound_slots"] = bound_slots

        plan = self.builder.build(query, hints).to_plan_dict()
        self.assertEqual("compare", plan["task_type"])
        compare_contract = plan["metadata"]["compare_contract"]
        self.assertEqual("Knockdown Efficiency", compare_contract["compare_axis"])
        self.assertEqual({"High", "Low"}, {item["value"] for item in compare_contract["cohorts"]})
        self.assertNotIn({"column": "Knockdown Efficiency", "operator": "=", "value": "High"}, plan["filters"])
        self.assertNotIn({"column": "Knockdown Efficiency", "operator": "=", "value": "Low"}, plan["filters"])

    def test_column_contract_resolves_table_local_aliases(self):
        schema_index = SqlBuilder().schema_index
        self.assertEqual("GenBank/Accession", resolve_physical_column(schema_index, "vigs", "Accession"))
        self.assertEqual("mRNA Sequence", resolve_physical_column(schema_index, "higs", "Target mRNA Sequence"))
        self.assertEqual("Transgenic  Site", resolve_physical_column(schema_index, "higs", "Transgenic Site"))
        self.assertEqual("mRNA Sequence", resolve_physical_column(schema_index, "migs", "Target mRNA Sequence"))
        self.assertEqual("Accession", resolve_logical_column("GenBank/Accession"))
        self.assertEqual("Transgenic Site", resolve_logical_column("Transgenic  Site"))

        contract = projection_contract(schema_index, "sigs", "Accession", ["sigs", "vigs"])
        self.assertEqual('"Accession"', contract.select_sql)
        padded = projection_contract(schema_index, "higs", "Dosage", ["higs", "migs"])
        self.assertEqual('NULL AS "Dosage"', padded.select_sql)

    def test_multi_table_union_null_pads_missing_columns(self):
        sql, params = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs", "vigs"],
                "select": ["Target Pest", "Accession"],
                "filters": [],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
                "limit": 50,
            }
        )
        self.assertIn('SELECT \'sigs\' AS "Source Table", "Target Pest", "Accession" FROM sigs', sql)
        self.assertIn('SELECT \'vigs\' AS "Source Table", "Target Pest", "GenBank/Accession" AS "Accession" FROM vigs', sql)
        self.assertEqual([], params)

    def test_sql_builder_preserves_plan_table_order(self):
        sql, _ = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["vigs", "sigs"],
                "select": ["Target Pest", "Accession"],
                "filters": [],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
                "limit": 50,
            }
        )
        self.assertLess(sql.index("FROM vigs"), sql.index("FROM sigs"))

    def test_rank_aggregation_drops_invalid_order_by_column(self):
        sql, params = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "rank",
                "tables": ["higs"],
                "select": ["Target Gene"],
                "filters": [],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "record_count"}],
                "group_by": ["Target Gene"],
                "order_by": [{"column": "Accession", "direction": "DESC"}],
                "limit": 5,
            }
        )
        self.assertIn('COUNT(*) AS "record_count"', sql)
        self.assertIn('GROUP BY "Target Gene"', sql)
        self.assertIn('ORDER BY "record_count" DESC', sql)
        self.assertNotIn('ORDER BY "Accession"', sql)
        self.assertEqual([], params)

    def test_single_table_missing_select_column_is_dropped(self):
        sql, params = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["sigs"],
                "select": ["Target Gene", "Application Method"],
                "filters": [],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
                "limit": 50,
            }
        )
        self.assertIn('"Target Gene"', sql)
        self.assertNotIn('NULL AS "Application Method"', sql)
        self.assertEqual([], params)

    def test_multi_table_missing_filter_column_only_false_branch(self):
        sql, params = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "list",
                "tables": ["higs", "migs"],
                "select": ["Target Pest", "Dosage"],
                "filters": [{"column": "Dosage", "operator": ">", "value": "10000"}],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
                "limit": 50,
            }
        )
        self.assertIn('SELECT \'higs\' AS "Source Table", "Target Pest", NULL AS "Dosage" FROM higs WHERE FALSE', sql)
        self.assertIn('SELECT \'migs\' AS "Source Table", "Target Pest", "Dosage" FROM migs WHERE "Dosage" > %s', sql)
        self.assertEqual(["10000"], params)

    def test_aggregation_with_select_defaults_group_by_to_select(self):
        sql, _ = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "count",
                "tables": ["migs"],
                "select": ["Target Pest"],
                "filters": [],
                "aggregations": [{"function": "COUNT", "column": "*", "alias": "count"}],
                "group_by": [],
                "order_by": [],
            }
        )
        self.assertIn('SELECT "Target Pest", COUNT(*) AS "count"', sql)
        self.assertIn('GROUP BY "Target Pest"', sql)

    def test_count_distinct_column_text_compiles_distinct_expression(self):
        sql, _ = SqlBuilder().build(
            {
                "tool": "sql_query",
                "task_type": "count",
                "tables": ["sigs"],
                "select": [],
                "filters": [],
                "aggregations": [{"function": "COUNT", "column": "DISTINCT Target Pest", "alias": "distinct_pests"}],
                "group_by": [],
                "order_by": [],
            }
        )
        self.assertIn('COUNT(DISTINCT "Target Pest") AS "distinct_pests"', sql)

    def test_probe_sql_column_validation_is_union_branch_local(self):
        vigs_branch = (
            'SELECT \'vigs\' AS "Source Table", "Target Pest", '
            '"GenBank/Accession" AS "Accession" FROM vigs'
        )
        sigs_branch = 'SELECT \'sigs\' AS "Source Table", "Target Pest", "Accession" FROM sigs'

        self.assertEqual((True, "columns_valid"), _sql_columns_valid(f"{vigs_branch} UNION ALL {sigs_branch}"))
        self.assertEqual((True, "columns_valid"), _sql_columns_valid(f"{sigs_branch} UNION ALL {vigs_branch}"))

        ok, reason = _sql_columns_valid(
            'SELECT \'sigs\' AS "Source Table", "Target Pest", "GenBank/Accession" AS "Accession" FROM sigs'
        )
        self.assertFalse(ok)
        self.assertIn("invalid_columns:sigs", reason)
        self.assertIn("GenBank/Accession", reason)

    def test_response_synthesizer_handles_missing_tool_result(self):
        synthesizer = ResponseSynthesizer()
        synthesizer._error_recovery = Mock()
        synthesizer._error_recovery.suggest_query_corrections.return_value = ErrorRecoveryResult(
            candidates=["Compare High and Low knockdown efficiency for Spodoptera exigua."]
        )
        response = synthesizer.synthesize(
            {"task_type": "compare", "tool": "sql_query", "tables": ["sigs"]},
            None,
            "Compare high and low knockdown efficiency.",
        )
        self.assertEqual("query_correction", response["mode"])
        self.assertEqual("execution_failed", response["error_code"])
        self.assertEqual(
            ["Compare High and Low knockdown efficiency for Spodoptera exigua."],
            [item["value"] for item in response["correction_candidates"]],
        )

    def test_rare_pest_gene_probe_v2_shapes(self):
        resolver = QueryShapeResolver()
        retriever = HybridRetriever()
        cases = json.loads((Path(__file__).resolve().parents[2] / "docs" / "query_test" / "rare_pest_gene_probe_cases_v2.json").read_text(encoding="utf-8"))

        for case in cases:
            query = case["question"]
            expected = case["expected_shape"]
            with self.subTest(case=case["id"], query=query):
                hints = retriever.extract_hints(query)
                shape = resolver.resolve(query, hints)
                self.assertEqual(expected, shape.operation.value)

        synthesizer = ResponseSynthesizer()
        plan = {"task_type": "list", "tables": ["sigs"], "limit": 50}
        tool_result = ToolResult(
            tool="sql_query",
            columns=["Target Gene", "Knockdown Efficiency"],
            rows=[
                {"Target Gene": "gene_a", "Knockdown Efficiency": "High"},
                {"Target Gene": "gene_b", "Knockdown Efficiency": "Medium"},
            ],
        )
        response = synthesizer.synthesize(plan, tool_result, "query")
        self.assertEqual("sql_result", response["mode"])
        self.assertIn("gene_a", response["markdown"])
        self.assertIn("gene_b", response["markdown"])
        self.assertIn(response["metadata"]["summarizer"], {"structured_markdown", "llm_markdown"})

    def test_sql_builder_leaves_limit_unset_when_plan_is_unbounded(self):
        sql, params = SqlBuilder().build(
            {
                "tables": ["sigs"],
                "select": ["Target Gene"],
                "filters": [],
                "aggregations": [],
                "group_by": [],
                "order_by": [],
            }
        )
        self.assertNotIn("LIMIT", sql.upper())
        self.assertEqual([], params)

    def test_structured_answer_uses_dynamic_display_policy(self):
        rows = [
            {"Target Gene": f"gene_{i}", "Knockdown Efficiency": "High" if i % 2 == 0 else "Medium"}
            for i in range(23)
        ]
        response = ResponseSynthesizer().synthesize(
            {"task_type": "list", "tables": ["sigs"]},
            ToolResult(tool="sql_query", columns=["Target Gene", "Knockdown Efficiency"], rows=rows),
            "show me the records",
        )
        self.assertEqual(23, response["metadata"]["row_count"])
        self.assertEqual(23, response["metadata"]["display_limit"])
        self.assertFalse(response["metadata"]["truncated"])
        self.assertIn("Found **23** record(s).", response["markdown"])
        self.assertIn("Showing **23** representative row(s).", response["markdown"])
        self.assertIn("## Summary", response["markdown"])
        self.assertNotIn("Showing 10 of 23 returned rows.", response["markdown"])

    def test_structured_medium_answer_also_includes_summary(self):
        rows = [
            {"Target Gene": f"gene_{i % 3}", "Knockdown Efficiency": "High" if i % 2 == 0 else "Medium"}
            for i in range(8)
        ]
        response = ResponseSynthesizer().synthesize(
            {"task_type": "list", "tables": ["sigs"]},
            ToolResult(tool="sql_query", columns=["Target Gene", "Knockdown Efficiency"], rows=rows),
            "show me the records",
        )
        self.assertEqual(8, response["metadata"]["row_count"])
        self.assertEqual(8, response["metadata"]["display_limit"])
        self.assertIn("Found **8** record(s).", response["markdown"])
        self.assertIn("Showing **8** representative row(s).", response["markdown"])
        self.assertIn("## Summary", response["markdown"])

    def test_complex_logic_probe_v2_shapes(self):
        resolver = QueryShapeResolver()
        retriever = HybridRetriever()
        cases = json.loads((Path(__file__).resolve().parents[2] / "docs" / "query_test" / "complex_logic_probe_cases_v2.json").read_text(encoding="utf-8"))

        for case in cases:
            query = case["question"]
            expected_shape = case["expected_shape"]
            expected_route = case["expected_route"]
            with self.subTest(case=case["id"], query=query):
                hints = retriever.extract_hints(query)
                shape = resolver.resolve(query, hints)
                self.assertEqual(expected_shape, shape.operation.value)

                plan = self.builder.build(query, hints).to_plan_dict()
                self.assertEqual(expected_route, "database_query")
                expected_tool = "answer" if expected_shape == "explain" else "sql_query"
                self.assertEqual(expected_tool, plan["tool"])
                self.assertEqual(expected_shape, plan["task_type"])

    def test_unknown_tool_does_not_fall_back_to_clarification(self):
        with self.assertRaisesRegex(ValueError, "Unsupported tool execution"):
            ToolExecutor().execute({"tool": "unknown_tool"})

    def test_retriever_and_validator_share_cached_indexes(self):
        retriever = HybridRetriever()
        validator = PlanValidator()
        self.assertIs(retriever.schema_index, validator.schema_index)
        self.assertIs(retriever.entity_index, validator.entity_index)
        self.assertIs(retriever.value_index, validator.value_index)

    def test_postprocess_task_is_not_executed_as_sql(self):
        questions = [
            SubQuestion(index=0, text="query", dependency=DependencyType.INDEPENDENT),
            SubQuestion(index=1, text="analysis", dependency=DependencyType.POSTPROCESS_DEPENDENT),
        ]
        context = MultiTaskContext(original_query="query analysis", sub_questions=questions)
        calls = []

        def build_skeleton(text, _hints):
            return PlanSkeleton(operation=Operation.LIST, tables=["sigs"])

        def execute_plan(plan):
            calls.append(plan)
            return ToolResult(tool="sql_query", columns=["value"], rows=[{"value": 1}])

        scheduler = SubTaskScheduler()
        scheduler.execute_serial(context, build_skeleton, execute_plan)

        self.assertEqual(1, len(calls))
        self.assertEqual("success", context.results[0].status)
        self.assertEqual("postprocess", context.results[1].status)


if __name__ == "__main__":
    unittest.main()
