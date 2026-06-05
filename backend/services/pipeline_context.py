# -*- coding: utf-8 -*-
"""Unified pipeline context — replaces the untyped `hints: dict`.

Phase 1 of the data-contract migration.  Existing components still receive
`hints` via `to_hints()`; new code should read from the typed fields.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)


# ── Typed sub-objects ──────────────────────────────────────────────────

@dataclass
class RetrievalHints:
    """Output of `HybridRetriever.extract_hints`."""

    table_hints: list[str] = field(default_factory=list)
    schema_matches: list[dict] = field(default_factory=list)
    entity_hints: dict = field(default_factory=dict)
    gene_candidates: list[dict] = field(default_factory=list)
    pattern_candidates: list[dict] = field(default_factory=list)
    value_mappings: list[dict] = field(default_factory=list)
    index_candidates: list[dict] = field(default_factory=list)
    query_surface: dict = field(default_factory=dict)


@dataclass
class SemanticSignals:
    """Signals extracted from SemanticFrame, injected by `ai_service`."""

    frame_operations: list[str] = field(default_factory=list)
    frame_relations: list[dict] = field(default_factory=list)
    frame_question_type: str = ""


# ── PipelineContext ────────────────────────────────────────────────────

@dataclass
class PipelineContext:
    """Single source of truth flowing through the entire pipeline.

    `decision` and `bound` are typed as `Any` so they can hold the
    existing `CapabilityDecision` / `BoundSlots` objects without
    requiring an immediate conversion.  Phase-2 migration will tighten
    these types once all consumers are updated.
    """

    query: str = ""
    retrieval: RetrievalHints = field(default_factory=RetrievalHints)
    signals: SemanticSignals = field(default_factory=SemanticSignals)
    decision: Any = None          # CapabilityDecision (capability_router)
    bound: Any = None             # BoundSlots (trusted_slot_binder)
    semantic_ir: Any = None       # SemanticIR (analytic_intent)

    # ── LLM-First pipeline stages ─────────────────────────────────────
    query_genes: list[dict] = field(default_factory=list)     # Stage 5: GeneExtractor
    llm_plan: dict | None = None                              # Stage 6: LlmPlanGenerator
    llm_plan_errors: list[str] = field(default_factory=list)  # Stage 6: errors
    validated_plan: dict | None = None                        # Stage 7: SlotValidator
    slot_fixes: list[dict] = field(default_factory=list)      # Stage 7: fixes applied
    route_prior: dict = field(default_factory=dict)            # Transaction: soft route prior
    trusted_constraints: dict = field(default_factory=dict)    # Transaction: invariant inputs
    validation_errors: list[dict] = field(default_factory=list)  # Transaction: submit errors
    repair_attempted: bool = False                             # Transaction: repair pass marker
    repair_status: str = ""                                    # Transaction: accept/repair/reject state
    repaired_plan: dict | None = None                          # Transaction: repaired LLM plan
    rejected_llm_edits: list[dict] = field(default_factory=list)  # Transaction: unsafe changes
    sql_compile_status: dict = field(default_factory=dict)     # Transaction: SQL compile/execute status
    execution_result: Any = None                              # Stage 8: ToolExecutor
    response: dict | None = None                              # Stage 9: ResponseSynthesizer
    sub_questions: list[str] = field(default_factory=list)  # Multi-task decomposed
    conversation_history: list[dict] = field(default_factory=list)  # Recent messages for context

    # ── Timing support ────────────────────────────────────────────────
    timings: dict[str, float] = field(default_factory=lambda: {
        "route": 0.0, "retrieval": 0.0, "db": 0.0, "llm": 0.0, "synthesis": 0.0,
    })

    # ── Backward-compat layer ──────────────────────────────────────────

    def to_hints(self) -> dict:
        """Emit a `hints`-shaped dict for components not yet migrated."""
        return {
            "table_hints": self.retrieval.table_hints,
            "schema_matches": self.retrieval.schema_matches,
            "entity_hints": self.retrieval.entity_hints,
            "gene_candidates": self.retrieval.gene_candidates,
            "pattern_candidates": self.retrieval.pattern_candidates,
            "value_mappings": self.retrieval.value_mappings,
            "index_candidates": self.retrieval.index_candidates,
            "query_surface": self.retrieval.query_surface,
            "frame_operations": self.signals.frame_operations,
            "frame_relations": self.signals.frame_relations,
            "frame_question_type": self.signals.frame_question_type,
            "capability_result": self.decision,
            "capability_decision": self.decision,
            "bound_slots": self.bound,
            "semantic_ir": self.semantic_ir,
        }

    @classmethod
    def from_hints(cls, query: str, hints: dict) -> PipelineContext:
        """Build from an existing `hints` dict (incremental migration)."""
        return cls(
            query=query,
            retrieval=RetrievalHints(
                table_hints=hints.get("table_hints") or [],
                schema_matches=hints.get("schema_matches") or [],
                entity_hints=hints.get("entity_hints") or {},
                gene_candidates=hints.get("gene_candidates") or [],
                pattern_candidates=hints.get("pattern_candidates") or [],
                value_mappings=hints.get("value_mappings") or [],
                index_candidates=hints.get("index_candidates") or [],
                query_surface=hints.get("query_surface") or {},
            ),
            signals=SemanticSignals(
                frame_operations=hints.get("frame_operations") or [],
                frame_relations=hints.get("frame_relations") or [],
                frame_question_type=hints.get("frame_question_type") or "",
            ),
            decision=hints.get("capability_result"),
            bound=hints.get("bound_slots"),
            semantic_ir=hints.get("semantic_ir"),
        )

    # ── Stage validation ───────────────────────────────────────────────

    def validate_stage(self, stage: str) -> list[str]:
        """Return a list of warnings for the named pipeline stage.

        Call this *after* a stage completes to detect data-loss early.
        Returns an empty list when everything looks healthy.
        """
        errors: list[str] = []

        if stage == "post_retrieval":
            if not self.retrieval.schema_matches:
                errors.append("retrieval.schema_matches is empty")

        elif stage == "post_binding":
            cap = getattr(self.decision, "capability", "")
            req = getattr(self.decision, "requires_sql", False)
            if req and self.bound and not getattr(self.bound, "filters", None):
                errors.append("bound.filters is empty for SQL-required query")
            if cap == "database_query" and self.bound and not getattr(self.bound, "tables", None):
                errors.append("bound.tables is empty for database_query")

        elif stage == "pre_skeleton":
            req = getattr(self.decision, "requires_sql", False)
            if req and self.bound and not getattr(self.bound, "filters", None):
                errors.append("FILTER LOSS: bound.filters not propagated to skeleton")

        elif stage == "pre_execution":
            if not self.validated_plan:
                errors.append("validated_plan is None before execution")

        if errors:
            for err in errors:
                log.warning("[PipelineContext] %s @ stage=%s | query=%s",
                            err, stage, (self.query or "")[:80])

        return errors
