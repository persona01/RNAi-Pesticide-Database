"""Build deterministic execution skeletons before LLM planning.

This module constructs a `PlanSkeleton` from canonical indexes and the
resolved operation shape.  Fields locked by the skeleton must not be
overwritten by the LLM planner; the validator enforces this.

Skeleton fields:
  operation, tables, select, aggregations, group_by, order_by, limit,
  output_mode, filters (partial), pending_slot, resolved_slots,
  slot_provenance, dependency, subquestion_id
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .query_shape_resolver import Operation, QueryShapeResolver, ShapeResult
from .scope_resolver import ScopeResolution, ScopeResolver
from .lexical_rules import DEFAULT_RESEARCH_TABLES
from .pipeline_context import PipelineContext


@dataclass
class SlotProvenance:
    """Tracks how a slot was filled for auditability."""
    slot: str
    value: Any
    source: str  # "rule", "entity_index", "value_index", "schema_index", "llm", "user_clarification"
    score: float = 1.0


@dataclass
class PlanSkeleton:
    """Pre-filled execution skeleton that constrains the LLM planner."""
    operation: Operation | str = ""
    tables: list[str] = field(default_factory=list)
    filters: list[dict] = field(default_factory=list)
    select: list[str] = field(default_factory=list)
    aggregations: list[dict] = field(default_factory=list)
    group_by: list[str] = field(default_factory=list)
    order_by: list[dict] = field(default_factory=list)
    limit: int | None = None
    output_mode: str = "table"  # "table", "single_value", "navigate", "answer"

    # Clarification support
    pending_slot: str | None = None
    resolved_slots: list[SlotProvenance] = field(default_factory=list)
    slot_provenance: dict[str, SlotProvenance] = field(default_factory=dict)

    # Multi-task support
    dependency: str | None = None  # independent, shared_scope, result_dependent, etc.
    subquestion_id: str | None = None
    scope_reason: str = ""
    scope_provenance: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    # Convenience
    @property
    def locked_fields(self) -> set[str]:
        """Fields that the LLM planner must NOT override."""
        fields = {"operation"}
        if self.tables:
            fields.add("tables")
        if self.select:
            fields.add("select")
        if self.aggregations:
            fields.add("aggregations")
        if self.group_by:
            fields.add("group_by")
        if self.output_mode:
            fields.add("output_mode")
        return fields

    def to_plan_dict(self) -> dict:
        """Convert skeleton to a dictionary compatible with existing planner format."""
        operation = self.operation.value if isinstance(self.operation, Operation) else str(self.operation)
        plan = {
            "tool": _operation_to_tool(self.operation),
            "task_type": operation,
            "tables": list(self.tables),
            "filters": list(self.filters),
            "select": list(self.select),
            "aggregations": list(self.aggregations),
            "group_by": list(self.group_by),
            "order_by": list(self.order_by),
        }
        if self.limit is not None:
            plan["limit"] = self.limit
        if self.metadata:
            plan["metadata"] = dict(self.metadata)
        if self.output_mode == "navigate":
            plan["tool"] = "open_table"
        elif self.output_mode == "answer":
            plan["tool"] = "answer"
        return plan

    def merge_llm_plan(self, llm_plan: dict) -> dict:
        """Merge LLM planner output into skeleton, preserving locked fields.

        The LLM may only *add* or *refine* fields, never override locked ones.
        """
        merged = dict(llm_plan)

        # Restore locked fields from skeleton
        if "operation" in self.locked_fields:
            merged["task_type"] = str(self.operation)
            merged["tool"] = _operation_to_tool(self.operation)
        if "tables" in self.locked_fields and self.tables:
            merged["tables"] = list(self.tables)
        if "select" in self.locked_fields and self.select:
            merged["select"] = list(self.select)
        if "aggregations" in self.locked_fields and self.aggregations:
            merged["aggregations"] = list(self.aggregations)
        if "group_by" in self.locked_fields and self.group_by:
            merged["group_by"] = list(self.group_by)
        if "output_mode" in self.locked_fields and self.output_mode:
            # output_mode handled via tool mapping
            pass

        return merged


def _operation_to_tool(operation: Operation | str) -> str:
    """Map operation shape to existing tool name."""
    op = operation.value if isinstance(operation, Operation) else str(operation)
    mapping = {
        "count": "sql_query",
        "list": "sql_query",
        "distribution": "sql_query",
        "rank": "sql_query",
        "compare": "sql_query",
        "lookup": "sql_query",
        "explain": "answer",
        "navigate": "open_table",
        "clarify": "clarify",
        "unknown": "answer",
    }
    return mapping.get(op, "sql_query")


class PlanSkeletonBuilder:
    """Constructs a PlanSkeleton from canonical indexes and shape resolution."""

    def __init__(self, schema_index=None, entity_index=None, value_index=None, query_pattern_index=None, scope_resolver=None):
        self.schema_index = schema_index
        self.entity_index = entity_index
        self.value_index = value_index
        self.query_pattern_index = query_pattern_index
        self.scope_resolver = scope_resolver or ScopeResolver()
        self._shape_resolver = None

    @property
    def shape_resolver(self):
        if self._shape_resolver is None:
            self._shape_resolver = QueryShapeResolver(
                schema_index=self.schema_index,
                entity_index=self.entity_index,
                value_index=self.value_index,
            )
        return self._shape_resolver

    def build(self, query: str, hints: dict | None = None, *, ctx: PipelineContext | None = None) -> PlanSkeleton:
        """Build a skeleton from query and retrieval hints."""
        # PipelineContext takes precedence; fall back to hints dict.
        if ctx is not None:
            hints = ctx.to_hints()
        hints = hints or {}
        if hints.get("capability_result"):
            return self._fill_from_capability(query, hints, ctx=ctx)
        if hints.get("semantic_ir"):
            return self._fill_from_semantic_ir(hints["semantic_ir"], hints)
        shape = self.shape_resolver.resolve(query, hints, ctx=ctx)
        return self._fill_from_shape(query, shape, hints)

    def resolve_scope(self, query: str, hints: dict | None = None) -> ScopeResolution:
        return self.scope_resolver.resolve(query, hints)

    def _fill_from_capability(self, query: str, hints: dict, *, ctx: PipelineContext | None = None) -> PlanSkeleton:
        capability = hints.get("capability_result")
        capability_name = getattr(capability, "capability", str(capability))
        bound = hints.get("bound_slots")
        tables = list(getattr(bound, "tables", None) or getattr(capability, "tables", None) or hints.get("table_hints") or [])
        filters = list(getattr(bound, "filters", None) or [])
        metadata = {
            "capability": capability_name,
            "capability_reason": getattr(capability, "reason", ""),
            "bound_slots": bound.to_metadata() if hasattr(bound, "to_metadata") else {},
        }

        if capability_name == "concept_answer":
            return PlanSkeleton(
                operation=Operation.EXPLAIN,
                tables=[],
                filters=[],
                output_mode="answer",
                metadata=metadata,
            )

        if capability_name == "frontend_navigation":
            return PlanSkeleton(
                operation=Operation.NAVIGATE,
                tables=tables,
                filters=[],
                output_mode="navigate",
                metadata=metadata,
            )

        if capability_name in {"record_lookup", "evidence_lookup"}:
            if capability_name == "evidence_lookup" and not tables:
                tables = list(DEFAULT_RESEARCH_TABLES)
            if not tables:
                scope = self.resolve_scope(query, hints)
                tables = list(scope.tables)
            if not tables and capability_name == "evidence_lookup":
                tables = list(DEFAULT_RESEARCH_TABLES)
            return PlanSkeleton(
                operation=Operation.LIST,
                tables=tables,
                filters=filters,
                select=list(getattr(bound, "select", None) or ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]),
                output_mode="table",
                metadata=metadata,
            )

        if capability_name == "aggregate_query":
            shape = self.shape_resolver.resolve(query, hints)
            skeleton = self._fill_from_shape(query, shape, hints)
            skeleton.filters = filters or skeleton.filters
            if tables:
                skeleton.tables = tables
            self._apply_bound_slots(skeleton, bound, filters)
            skeleton.metadata = metadata
            if shape.operation == Operation.COMPARE:
                self._apply_compare_contract(skeleton, query, hints)
            return skeleton

        shape = self.shape_resolver.resolve(query, hints)
        skeleton = self._fill_from_shape(query, shape, hints)
        self._apply_bound_slots(skeleton, bound, filters)
        skeleton.metadata = metadata
        return skeleton

    @staticmethod
    def _apply_bound_slots(skeleton: PlanSkeleton, bound, filters: list) -> None:
        """Merge bound-slot filters, resolved_slots, and select into skeleton."""
        if filters and not skeleton.filters:
            skeleton.filters = filters
        if bound and hasattr(bound, 'slots') and not skeleton.resolved_slots:
            skeleton.resolved_slots = [
                SlotProvenance(
                    slot=s.column, value=s.value,
                    source=getattr(s, 'source', ''),
                    score=getattr(s, 'confidence', 1.0),
                )
                for s in bound.slots
            ]
        if bound and not skeleton.select:
            bound_select = getattr(bound, 'select', None)
            if bound_select and str(getattr(skeleton.operation, 'value', skeleton.operation)) in ('list', 'rank', 'distribution', 'lookup'):
                skeleton.select = list(bound_select)

    def _fill_from_semantic_ir(self, ir, hints: dict) -> PlanSkeleton:
        operation = Operation(getattr(ir, "shape", "list"))
        filters = []
        for item in list(getattr(ir, "constraints", []) or []) + list(getattr(ir, "negative_constraints", []) or []):
            if isinstance(item, dict):
                filters.append(dict(item))

        skeleton = PlanSkeleton(
            operation=operation,
            tables=list(getattr(ir, "tables", []) or []),
            filters=filters,
            select=list(getattr(ir, "select", []) or []),
            aggregations=list(getattr(ir, "aggregations", []) or []),
            group_by=list(getattr(ir, "group_by", []) or []),
            order_by=list(getattr(ir, "order_by", []) or []),
            output_mode=getattr(ir, "output_mode", "table") or "table",
            scope_reason=getattr(ir, "scope_policy", ""),
            metadata={
                "semantic_ir": {
                    "shape": getattr(ir, "shape", ""),
                    "scope_policy": getattr(ir, "scope_policy", ""),
                    "locked_fields": sorted(getattr(ir, "locked_fields", set()) or []),
                    "diagnostics": dict(getattr(ir, "diagnostics", {}) or {}),
                    "blocking_slots": list(getattr(ir, "blocking_slots", []) or []),
                }
            },
        )
        for slot in getattr(ir, "slots", []) or []:
            column = getattr(slot, "column", None)
            value = getattr(slot, "value", None)
            if column:
                provenance = SlotProvenance(
                    slot=column,
                    value=value,
                    source=getattr(slot, "source", "semantic_ir"),
                    score=1.0,
                )
                skeleton.resolved_slots.append(provenance)
                skeleton.slot_provenance[column] = provenance
        if operation == Operation.COMPARE:
            self._apply_compare_contract(skeleton, "", hints, ir)
        return skeleton

    def _apply_compare_contract(self, skeleton: PlanSkeleton, query: str, hints: dict, ir=None) -> None:
        contract = {}
        if ir is not None:
            diagnostics = getattr(ir, "diagnostics", {}) or {}
            contract = dict(getattr(ir, "compare_contract", {}) or diagnostics.get("compare_contract", {}) or {})
        if not contract:
            semantic_ir = hints.get("semantic_ir")
            contract = dict(getattr(semantic_ir, "compare_contract", {}) or {})
        if not contract:
            bound_slots = hints.get("bound_slots")
            contract = dict(getattr(bound_slots, "compare_contract", {}) or {})
        if not contract:
            return

        compare_axis = str(contract.get("compare_axis") or "")
        cohorts = [
            item for item in list(contract.get("cohorts") or [])
            if isinstance(item, dict) and item.get("value") not in (None, "")
        ]
        if not compare_axis or len(cohorts) < 2:
            return

        cohort_values = {str(item.get("value")) for item in cohorts}
        skeleton.metadata = dict(skeleton.metadata or {})
        skeleton.metadata["compare_contract"] = {
            "compare_axis": compare_axis,
            "cohorts": cohorts,
            "shared_constraints": list(contract.get("shared_constraints") or []),
            "measure": contract.get("measure"),
        }
        skeleton.filters = [
            item
            for item in list(skeleton.filters or [])
            if not (item.get("column") == compare_axis and str(item.get("value")) in cohort_values)
        ]
        if not skeleton.select:
            skeleton.select = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
        skeleton.aggregations = []
        skeleton.group_by = []
        skeleton.order_by = []

    def _fill_from_shape(self, query: str, shape: ShapeResult, hints: dict) -> PlanSkeleton:
        """Fill skeleton fields using shape + canonical indexes."""
        skeleton = PlanSkeleton(
            operation=shape.operation,
            tables=list(shape.tables or []),
            select=list(shape.suggested_select or []),
            aggregations=list(shape.suggested_aggregations or []),
            group_by=list(shape.suggested_group_by or []),
            order_by=list(shape.suggested_order_by or []),
            limit=shape.suggested_limit,
            output_mode=shape.suggested_output_mode,
        )

        if not skeleton.tables:
            scope = self.resolve_scope(query, hints)
            skeleton.tables = list(scope.tables)
            skeleton.scope_reason = scope.reason
            skeleton.scope_provenance = list(scope.provenance)
            if not skeleton.tables and shape.operation in {Operation.RANK, Operation.LIST, Operation.DISTRIBUTION, Operation.COMPARE, Operation.EXPLAIN}:
                skeleton.tables = list(DEFAULT_RESEARCH_TABLES)
                if not skeleton.scope_reason:
                    skeleton.scope_reason = "default_research_scope"
                skeleton.scope_provenance.append({"source": "default_scope_rule", "value": list(DEFAULT_RESEARCH_TABLES)})

        # Augment with schema matches only for single-table lookups.
        if self.schema_index and len(skeleton.tables) == 1:
            schema_matches = hints.get("schema_matches", [])
            for match in schema_matches[:5]:
                col = match.get("column", "")
                if col and col not in skeleton.select and skeleton.operation in (Operation.LIST, Operation.LOOKUP):
                    skeleton.select.append(col)

        # Canonicalize entity values in the query → filters
        if self.entity_index:
            entity_hints = hints.get("entity_hints", {})
            for bucket in ("species_candidates", "order_candidates"):
                candidates = sorted(
                    entity_hints.get(bucket, []) or [],
                    key=lambda item: (-float(item.get("score", 0)), -len(str(item.get("matched_alias", "")))),
                )
                for item in candidates[:1]:
                    canonical = item.get("canonical_name") or item.get("scientific_name")
                    entity_type = item.get("entity_type", "")
                    if canonical and item.get("score", 0) >= 0.8:
                        column = _entity_column_for_type(entity_type)
                        if column:
                            existing = any(
                                f.get("column") == column and str(f.get("value")) == canonical
                                for f in skeleton.filters
                            )
                            if not existing:
                                skeleton.filters.append({
                                    "column": column,
                                    "operator": "=",
                                    "value": canonical,
                                })
                                provenance = SlotProvenance(
                                    slot=column,
                                    value=canonical,
                                    source="entity_index",
                                    score=item.get("score", 0),
                                )
                                skeleton.resolved_slots.append(provenance)
                                skeleton.slot_provenance[column] = provenance

        # Canonicalize value mappings → filters
        gene_candidates = hints.get("gene_candidates", []) or []
        if gene_candidates:
            for item in sorted(
                gene_candidates,
                key=lambda candidate: (-float(candidate.get("score", 0)), -len(str(candidate.get("matched_alias", "")))),
            )[:5]:
                canonical = str(item.get("canonical_name") or "").strip()
                if not canonical or item.get("score", 0) < 0.99:
                    continue
                existing = any(
                    f.get("column") == "Target Gene" and str(f.get("value")) == canonical
                    for f in skeleton.filters
                )
                if existing:
                    continue
                skeleton.filters.append({
                    "column": "Target Gene",
                    "operator": "=",
                    "value": canonical,
                })
                provenance = SlotProvenance(
                    slot="Target Gene",
                    value=canonical,
                    source="gene_index",
                    score=item.get("score", 0),
                )
                skeleton.resolved_slots.append(provenance)
                skeleton.slot_provenance["Target Gene"] = provenance

        if self.value_index:
            value_mappings = hints.get("value_mappings", [])
            for vm in value_mappings[:5]:
                col = vm.get("column", "")
                val = vm.get("value", "")
                if col and val and col not in ("*",) and _supports_value_filter(query, vm):
                    existing = any(
                        f.get("column") == col and str(f.get("value")) == val
                        for f in skeleton.filters
                    )
                    if not existing:
                        skeleton.filters.append({
                            "column": col,
                            "operator": "=",
                            "value": val,
                        })
                        provenance = SlotProvenance(
                            slot=col,
                            value=val,
                            source="value_index",
                            score=0.9,
                        )
                        skeleton.resolved_slots.append(provenance)
                        skeleton.slot_provenance[col] = provenance

        return skeleton


def _entity_column_for_type(entity_type: str) -> str | None:
    """Map entity type to its canonical filter column."""
    mapping = {
        "species": "Target Pest",
        "pest_order": "Pest Order",
        "pest": "Target Pest",
        "order": "Pest Order",
    }
    return mapping.get(entity_type)


def _supports_value_filter(query: str, mapping: dict) -> bool:
    column = mapping.get("column")
    lowered = str(query or "").lower()
    if column not in {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"}:
        alias = str(mapping.get("matched_alias", "") or "").lower()
        return bool(alias and alias in lowered)
    effect_terms = ("efficiency", "knockdown", "silencing", "\u6548\u7387", "\u6548\u679c", "\u6572\u4f4e")
    value_terms = (
        "high efficiency",
        "high knockdown",
        "strong knockdown",
        "\u9ad8\u6548",
        "\u6548\u7387\u9ad8",
        "\u4e2d\u7b49\u6548\u7387",
        "\u4f4e\u6548",
    )
    return any(term in lowered for term in effect_terms) and any(term in lowered for term in value_terms)
