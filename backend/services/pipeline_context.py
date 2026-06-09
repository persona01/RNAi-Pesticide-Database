# -*- coding: utf-8 -*-
"""Unified pipeline context — replaces the untyped `hints: dict`.

Phase 1 of the data-contract migration.  Existing components still receive
`hints` via `to_hints()`; new code should read from the typed fields.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from .contracts import AssistantResponse, PlanProposal, ToolResult, ValidatedPlan

log = logging.getLogger(__name__)


# ── Typed sub-objects ──────────────────────────────────────────────────

@dataclass
class RetrievalHints:
    """Output of `HybridRetriever.extract_hints`."""

    table_hints: list[str] = field(default_factory=list)
    schema_matches: list[dict] = field(default_factory=list)
    entity_hints: dict = field(default_factory=dict)
    gene_candidates: list[dict] = field(default_factory=list)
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

    request_id: str = field(default_factory=lambda: str(uuid4()))
    query: str = ""
    retrieval: RetrievalHints = field(default_factory=RetrievalHints)
    signals: SemanticSignals = field(default_factory=SemanticSignals)
    decision: Any = None          # CapabilityDecision (capability_router)
    bound: Any = None             # BoundSlots (trusted_slot_binder)
    semantic_ir: Any = None       # SemanticIR (analytic_intent)

    # ── LLM-First pipeline stages ─────────────────────────────────────
    query_genes: list[dict] = field(default_factory=list)     # Stage 5: GeneExtractor
    llm_plan: PlanProposal | None = None                      # Stage 6: LLM plan proposal
    llm_plan_errors: list[str] = field(default_factory=list)  # Stage 6: errors
    validated_plan: ValidatedPlan | None = None               # PlanGenerationPipeline accepted plan
    validated_plans: list[ValidatedPlan] = field(default_factory=list)
    route_prior: dict = field(default_factory=dict)            # Transaction: soft route prior
    trusted_constraints: dict = field(default_factory=dict)    # Transaction: invariant inputs
    validation_errors: list[dict] = field(default_factory=list)  # Transaction: submit errors
    sql_compile_status: dict = field(default_factory=dict)     # Transaction: SQL compile/execute status
    execution_result: ToolResult | None = None                # Stage 8: ToolExecutor
    response: AssistantResponse | None = None                 # Stage 9: ResponseSynthesizer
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

        elif stage == "pre_plan_generation":
            req = getattr(self.decision, "requires_sql", False)
            if req and self.bound and not getattr(self.bound, "filters", None):
                errors.append("FILTER LOSS: bound.filters not propagated to plan generation")

        elif stage == "pre_execution":
            if not self.validated_plan:
                errors.append("validated_plan is None before execution")

        if errors:
            for err in errors:
                log.warning("[PipelineContext] %s @ stage=%s | query=%s",
                            err, stage, (self.query or "")[:80])

        return errors
