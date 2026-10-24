from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from config import ASSISTANT_GATES_SOFT

from .catalog import EvidenceCatalog
from .contracts import (
    EvidenceItem,
    TOOL_PARAM_MODELS,
    ExecutableIntent,
    GraphEvidenceParams,
    ScopeFilter,
    SemanticProvenance,
    Task,
    ToolCall,
    ToolIntent,
)
from .tool_specs import TOOL_SPEC_REGISTRY
from .workbench_tool_contracts import (
    WORKBENCH_TOOLS, WORKBENCH_PARAM_MODELS, MaterialEvidenceParams,
    SequenceSimilarityParams, TableSummaryParams, validate_workbench_access,
    workbench_source_sets,
)


ANSWER_KIND_CAPABILITIES: dict[str, frozenset[str]] = {
    "count": frozenset({"count", "field_count", "presence_count", "distinct"}),
    "record_set": frozenset({"entity_rows", "filtered_rows", "text", "effect", "graph_evidence"}),
    "field_values": frozenset({
        "entity_rows", "filtered_rows", "text", "effect", "presence_summary", "graph_evidence",
    }),
    "distribution": frozenset({"distribution", "tuple_distribution"}),
    "ranking": frozenset({"rank", "group_rank"}),
    "comparison": frozenset({
        "compare_count", "compare_distribution", "distribution",
        "tuple_distribution", "rank",
    }),
    "canonical_mapping": frozenset({
        "ground_entity", "ground_gene", "ground_enum", "ground_reference",
    }),
    "boundary_response": frozenset(),
}


@dataclass(frozen=True)
class CompilerResult:
    tool_intent_id: str
    allowed: bool
    call: ToolCall | None = None
    reason_code: str = ""
    offending_path: str = ""
    diagnostics: dict[str, Any] | None = None
    semantic_provenance: SemanticProvenance | None = None
    executable_intent: ExecutableIntent | None = None

    def as_trace(self) -> dict[str, Any]:
        return {
            "tool_intent_id": self.tool_intent_id,
            "allowed": self.allowed,
            "tool_call": self.call.model_dump(mode="json") if self.call else None,
            "reason_code": self.reason_code,
            "offending_path": self.offending_path,
            "diagnostics": self.diagnostics or {},
            "semantic_provenance": (
                self.semantic_provenance.model_dump(mode="json")
                if self.semantic_provenance
                else None
            ),
            "executable_intent": (
                self.executable_intent.model_dump(mode="json")
                if self.executable_intent
                else None
            ),
        }


class ToolCallCompiler:
    def __init__(self, catalog: EvidenceCatalog, *, analysis_context=None):
        self.catalog = catalog
        self.analysis_context = analysis_context
        self.field_aliases = self.catalog.field_aliases()
        self.table_group_aliases = self.catalog.table_group_aliases()

    def compile_intents(
        self,
        intents: tuple[ToolIntent, ...],
        *,
        tasks: Mapping[str, Task],
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
        analysis_context=None,
    ) -> list[CompilerResult]:
        intent_tools = {item.id: item.tool for item in intents}
        return [
            self.compile_intent(
                intent,
                tasks=tasks,
                evidence=evidence,
                intent_evidence_ids=intent_evidence_ids,
                intent_tools=intent_tools,
                analysis_context=analysis_context,
            )
            for intent in intents
        ]

    def compile_intent(
        self,
        intent: ToolIntent,
        *,
        tasks: Mapping[str, Task],
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
        intent_tools: dict[str, str] | None = None,
        analysis_context=None,
    ) -> CompilerResult:
        if intent.task_id not in tasks:
            return self.reject(intent.id, "compiler_unknown_task", "task_id")
        if TOOL_SPEC_REGISTRY.get(intent.tool) is None:
            return self.reject(intent.id, "compiler_invalid_tool", "tool")
        task = tasks.get(intent.task_id)
        try:
            diagnostics: dict[str, Any] = {}
            if intent.tool not in WORKBENCH_TOOLS and analysis_context is None:
                mismatch = self._operation_mismatch(intent.tool, task)
                if mismatch:
                    if ASSISTANT_GATES_SOFT:
                        # Keep the call: downstream requirement coverage decides
                        # whether the result can support the answer.
                        diagnostics["operation_requirement_mismatch"] = mismatch
                    else:
                        raise ValueError("compiler_operation_requirement_mismatch")
            params = self._params_from_intent(
                intent,
                evidence=evidence,
                intent_evidence_ids=intent_evidence_ids,
                intent_tools=intent_tools or {},
                diagnostics=diagnostics,
                task=task,
                analysis_context=analysis_context if analysis_context is not None else self.analysis_context,
            )
            field_errors = TOOL_SPEC_REGISTRY.validate_field_contract(
                intent.tool,
                params,
                {
                    name: spec.roles
                    for name, spec in self.catalog.fields.items()
                },
            )
            if field_errors:
                _, reason = field_errors[0]
                raise ValueError(f"compiler_{reason}")
        except ValueError as exc:
            if intent.tool == "graph_evidence_query":
                return self.reject(intent.id, "compiler_invalid_graph_arguments", "argument_intent")
            return self.reject(intent.id, str(exc), "argument_intent")
        call = ToolCall(id=intent.id, task_id=intent.task_id, tool=intent.tool, params=params)
        try:
            call.validated_params()
        except (ValueError, TypeError) as exc:
            return self.reject(intent.id, "compiler_invalid_intent_shape", "argument_intent")
        provenance = self._semantic_provenance(intent, task, params, diagnostics)
        executable_intent = (
            ExecutableIntent(
                call=call,
                provenance=provenance,
            )
            if provenance is not None
            else None
        )
        return CompilerResult(
            tool_intent_id=intent.id,
            allowed=True,
            call=call,
            diagnostics=diagnostics,
            semantic_provenance=provenance,
            executable_intent=executable_intent,
        )

    def rejected_evidence(self, result: CompilerResult, *, call: ToolCall, round_number: int, evidence_id: str) -> EvidenceItem:
        from .contracts import EvidenceLineage

        return EvidenceItem(
            id=evidence_id,
            round=round_number,
            kind="gate_rejected_evidence",
            evidence_role="rejected_evidence",
            status="rejected",
            tool=call.tool,
            source_params=call.params,
            summary=f"{call.tool} rejected by compiler: {result.reason_code}",
            facts={"offending_path": result.offending_path, "diagnostics": result.diagnostics or {}},
            lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id),
            reason_code=result.reason_code,
        )

    @staticmethod
    def reject(tool_intent_id: str, reason: str, path: str) -> CompilerResult:
        return CompilerResult(tool_intent_id=tool_intent_id, allowed=False, reason_code=reason, offending_path=path)

    @staticmethod
    def _operation_mismatch(tool: str, task: Task | None) -> str:
        """Return a diagnostic when tool capability cannot serve the requirement.

        Formerly a hard reject. The answer-kind to capability table here is a
        second authority next to requirement coverage, so a mismatch is now
        reported instead of blocking execution.
        """

        if task is None:
            return ""
        capability = TOOL_SPEC_REGISTRY.require(tool).capabilities[0]
        if capability.startswith("ground_"):
            return ""
        allowed = {
            allowed_capability
            for requirement in task.requirements.answer_requirements
            for allowed_capability in ANSWER_KIND_CAPABILITIES[requirement.kind]
        }
        if allowed and capability not in allowed:
            return f"{capability} not in {sorted(allowed)}"
        return ""

    @staticmethod
    def _semantic_provenance(
        intent: ToolIntent,
        task: Task | None,
        params: dict[str, Any],
        diagnostics: dict[str, Any],
    ) -> SemanticProvenance:
        spec = TOOL_SPEC_REGISTRY.require(intent.tool)
        semantic_diagnostics = diagnostics.get("semantic_contract") or {}
        requested_concepts = tuple(dict.fromkeys(
            field
            for requirement in (
                task.requirements.answer_requirements if task is not None else ()
            )
            for field in requirement.field_concepts
        ))
        requested_domains = tuple(dict.fromkeys(
            domain
            for requirement in (
                task.requirements.answer_requirements if task is not None else ()
            )
            for domain in requirement.field_domains
        ))
        effective_scope = tuple(
            ScopeFilter.model_validate(item)
            for item in (params.get("scope") or ())
        )
        effective_scopes = tuple(
            tuple(ScopeFilter.model_validate(item) for item in side)
            for side in (params.get("scopes") or ())
        )
        resolved_fields = tuple(
            semantic_diagnostics.get("resolved_fields") or ()
        )
        return SemanticProvenance(
            task_id=intent.task_id,
            operation=spec.capabilities[0],
            field_scope_mode=(
                "semantic_domain"
                if semantic_diagnostics.get("mode") == "semantic_domain"
                else "explicit"
                if resolved_fields
                else
                "operation_only"
            ),
            requested_concepts=requested_concepts,
            requested_domains=requested_domains,
            resolved_fields=resolved_fields,
            effective_scope=effective_scope,
            effective_scopes=effective_scopes,
            table_group=str(params.get("table_group") or (
                "|".join(diagnostics.get("workbench_source_sets") or ("selected_materials",))
                if intent.tool in WORKBENCH_TOOLS else "all_rnai_tables")),
        )

    def _params_from_intent(
        self,
        intent: ToolIntent,
        *,
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
        intent_tools: dict[str, str],
        diagnostics: dict[str, Any],
        task: Task | None,
        analysis_context=None,
    ) -> dict[str, Any]:
        raw = dict(intent.argument_intent or {})
        self._validate_slots(intent.tool, raw)
        if intent.tool in WORKBENCH_TOOLS:
            return self._workbench_params(intent, raw, task, evidence, diagnostics, analysis_context)
        if intent.tool == "graph_evidence_query":
            # Validate the complete closed model before normalization can discard
            # unknown fields or turn malformed limits into usable arguments.
            if raw.get("limit") is not None:
                raw["limit"] = self._bounded_limit(raw["limit"], diagnostics, "limit_policy")
            if raw.get("offset") is not None:
                raw["offset"] = self._bounded_offset(raw["offset"], diagnostics)
            parsed = GraphEvidenceParams.model_validate(raw)
            params = parsed.model_dump(mode="json")
            params["table_group"] = self._table_group_from_requirement(
                intent.tool, raw.get("table_group"), task,
            )
            params["scope"] = self._canonical_scope_with_execution_refs(
                params["scope"], self._requirement_scope(intent, task),
            )
            if getattr(analysis_context, "sequence_chat", False):
                params["scope"] = self._sequence_class_scope(params["scope"], analysis_context)
            return GraphEvidenceParams.model_validate(params).model_dump(mode="json")
        semantic_fields = self._semantic_fields(
            intent,
            raw,
            task,
            diagnostics,
            report_mode=analysis_context is not None,
        )
        params: dict[str, Any] = {}
        params.update(TOOL_SPEC_REGISTRY.defaults(intent.tool))
        table_group = self._table_group_from_requirement(
            intent.tool,
            raw.get("table_group"),
            task,
        )
        if table_group:
            params["table_group"] = table_group
        if raw.get("limit") is not None:
            params["limit"] = self._bounded_limit(raw["limit"], diagnostics, "limit_policy")
        if raw.get("offset") is not None:
            params["offset"] = self._bounded_offset(raw["offset"], diagnostics)

        field = raw.get("field_concept")
        if field:
            params["field_concept"] = self.field(field)

        group_field = raw.get("group_field_concept")
        if group_field:
            params["group_field_concept"] = self.field(group_field)

        rank_field = raw.get("rank_field_concept")
        if rank_field:
            params["rank_field_concept"] = self.field(rank_field)

        if raw.get("field_concepts"):
            params["field_concepts"] = [self.field(item) for item in raw.get("field_concepts") or []]

        if raw.get("effect_fields"):
            params["effect_fields"] = [self.field(item) for item in raw.get("effect_fields") or []]

        self._apply_semantic_fields(intent.tool, params, semantic_fields)

        if raw.get("query") is not None:
            params["query"] = raw["query"]
        if raw.get("value") is not None:
            params["value"] = raw["value"]
        if raw.get("value_from"):
            params["value_from_evidence"] = self._value_ref(
                raw["value_from"],
                intent_evidence_ids,
                evidence,
                intent_tools,
                accepted_cardinalities=TOOL_SPEC_REGISTRY.reference_input_cardinalities(
                    intent.tool,
                    "value_from",
                ),
            )
            params["value_origin"] = params["value_from_evidence"]["evidence_id"]

        raw_scope = self.scope(
            raw.get("scope"),
            intent_evidence_ids,
            evidence,
            intent_tools,
        )
        raw_scopes = (
            self.compare_scopes(
                raw.get("scopes"),
                intent_evidence_ids,
                evidence,
                intent_tools,
            )
            if raw.get("scopes") is not None
            else []
        )
        shared_requirement_scope = self._requirement_scope(intent, task)
        requirement_scope_groups = self._requirement_scope_groups(intent, task)
        if self._is_grounding_tool(intent.tool):
            if raw_scope:
                params["scope"] = raw_scope
        elif intent.tool in {
            "compare_count_between_scopes",
            "compare_distribution_between_scopes",
        }:
            if not requirement_scope_groups:
                raise ValueError("compiler_missing_comparison_scope_contract")
            # One or more groups; each group becomes one side of the comparison.
            params["scopes"] = [
                self._canonical_scope_with_execution_refs(
                    raw_scopes[index] if index < len(raw_scopes) else [],
                    group,
                )
                for index, group in enumerate(requirement_scope_groups)
            ]
        else:
            canonical_scope = self._canonical_scope_with_execution_refs(
                raw_scope,
                shared_requirement_scope,
            )
            if canonical_scope:
                params["scope"] = canonical_scope
        if raw.get("group_limit") is not None:
            params["group_limit"] = self._bounded_limit(raw["group_limit"], diagnostics, "group_limit_policy")
        if raw.get("rank_limit") is not None:
            params["rank_limit"] = self._bounded_limit(raw["rank_limit"], diagnostics, "rank_limit_policy")
        if getattr(analysis_context, "sequence_chat", False):
            if "scopes" in params:
                params["scopes"] = [self._sequence_class_scope(group, analysis_context)
                                    for group in params["scopes"]]
            elif "scope" in TOOL_PARAM_MODELS[intent.tool].model_fields:
                params["scope"] = self._sequence_class_scope(params.get("scope", []), analysis_context)
        return params

    @staticmethod
    def _sequence_class_scope(scope, context):
        chosen = context.selected_rna_class
        if chosen == "unclassified":
            return scope
        existing = [item for item in scope if item.get("field_concept") == "rna_type"]
        if existing:
            if any(item.get("operator") != "eq" or item.get("value") != chosen for item in existing):
                raise ValueError("sequence_class_conflicts_with_question_scope")
            return scope
        return [*scope, {"field_concept": "rna_type", "operator": "eq", "value": chosen}]

    @staticmethod
    def _requirement_scope(
        intent: ToolIntent,
        task: Task | None,
    ) -> list[dict[str, Any]]:
        if task is None:
            return []
        requirements = list(task.requirements.answer_requirements)
        return [
            scope.model_dump(mode="json", exclude_none=True)
            for requirement in requirements
            for scope in requirement.scope
        ]

    @staticmethod
    def _requirement_scope_groups(
        intent: ToolIntent,
        task: Task | None,
    ) -> list[list[dict[str, Any]]]:
        if task is None:
            return []
        groups = [
            group
            for requirement in task.requirements.answer_requirements
            for group in requirement.scope_groups
        ]
        return [
            [
                scope.model_dump(mode="json", exclude_none=True)
                for scope in group
            ]
            for group in groups
        ]

    def _table_group_from_requirement(
        self,
        tool: str,
        raw_table_group: Any,
        task: Task | None,
    ) -> str:
        raw_group = self.table_group(raw_table_group) if raw_table_group else ""
        if task is None or self._is_grounding_tool(tool):
            return raw_group or "all_rnai_tables"
        source_sets = tuple(dict.fromkeys(
            source
            for requirement in task.requirements.answer_requirements
            for source in requirement.source_sets
        ))
        if "selected_materials" in source_sets and "database_public" not in source_sets:
            raise ValueError("compiler_source_set_conflict")
        canonical_sets = tuple(self.table_group(source) for source in source_sets
                               if source not in {"selected_materials", "database_public"})
        if "database_public" in source_sets and not canonical_sets:
            return raw_group or "all_rnai_tables"
        if raw_group and not canonical_sets and raw_group != "all_rnai_tables":
            raise ValueError("compiler_source_not_in_requirement")
        if raw_group and canonical_sets and raw_group not in canonical_sets:
            raise ValueError("compiler_source_set_conflict")
        if len(canonical_sets) == 1:
            return canonical_sets[0]
        if len(canonical_sets) > 1 and not raw_group:
            raise ValueError("compiler_ambiguous_source_set")
        return raw_group or "all_rnai_tables"

    @staticmethod
    def _is_grounding_tool(tool: str) -> bool:
        return TOOL_SPEC_REGISTRY.require(tool).capabilities[0].startswith("ground_")

    def _workbench_params(self, intent, raw, task, evidence, diagnostics, analysis_context):
        requirements = task.requirements.answer_requirements if task else ()
        report_mode = analysis_context is not None
        if any(r.scope or r.scope_groups for r in requirements):
            if report_mode:
                diagnostics["workbench_scope_note"] = "task_scope_not_applied_by_selected_tool"
            else:
                raise ValueError("compiler_workbench_unsupported_scope")
        sources = {s for r in requirements for s in r.source_sets}
        model = WORKBENCH_PARAM_MODELS[intent.tool]
        parsed = model.model_validate(raw)
        public = isinstance(parsed, SequenceSimilarityParams) and bool(parsed.table_group)
        if not isinstance(parsed, SequenceSimilarityParams) and "selected_materials" not in sources:
            if report_mode:
                diagnostics["workbench_source_note"] = "selected_material_query_differs_from_task_sources"
            else:
                raise ValueError("compiler_source_not_in_requirement")
        if public and "database_public" not in sources:
            if report_mode:
                diagnostics["workbench_source_note"] = "public_database_query_differs_from_task_sources"
            else:
                raise ValueError("compiler_source_not_in_requirement")
        if sources - {"database_public", "selected_materials"} and not public:
            if report_mode:
                diagnostics["workbench_source_note"] = "workbench_source_set_differs_from_task_sources"
            else:
                raise ValueError("compiler_source_set_conflict")
        if public:
            if report_mode:
                try:
                    raw["table_group"] = self._table_group_from_requirement(intent.tool, parsed.table_group, task)
                except ValueError as exc:
                    diagnostics["workbench_source_note"] = str(exc)
                    raw["table_group"] = self.table_group(parsed.table_group)
            else:
                raw["table_group"] = self._table_group_from_requirement(intent.tool, parsed.table_group, task)
        fields = tuple(dict.fromkeys(self.field(f) for r in requirements for f in r.field_concepts))
        declared_fields = tuple(dict.fromkeys(self.field(f) for f in parsed.field_concepts)) \
            if isinstance(parsed, MaterialEvidenceParams) else tuple(
                dict.fromkeys(self.field(f) for f in (parsed.field, parsed.group_by) if f)
            ) if isinstance(parsed, TableSummaryParams) else ()
        if declared_fields and (report_mode or not fields):
            fields = declared_fields
        if any(r.field_domains for r in requirements) and not (report_mode and declared_fields):
            raise ValueError("compiler_workbench_unsupported_domain")
        if isinstance(parsed, MaterialEvidenceParams):
            if parsed.field_concepts and not report_mode and set(parsed.field_concepts) != set(fields):
                raise ValueError("compiler_field_requirement_mismatch")
            raw["field_concepts"] = fields
        elif isinstance(parsed, TableSummaryParams):
            actual = {f for f in (parsed.field, parsed.group_by) if f}
            if actual != set(fields) and not report_mode:
                raise ValueError("compiler_field_requirement_mismatch")
        kinds = {r.kind for r in requirements}
        allowed = {"record_set", "field_values"}
        if isinstance(parsed, TableSummaryParams):
            allowed |= {"count"} if parsed.operation == "count" else (
                {"distribution"} if parsed.operation == "group_count" else set())
        if kinds - allowed and not report_mode:
            raise ValueError("compiler_operation_requirement_mismatch")
        parsed = model.model_validate(raw)
        resolved = validate_workbench_access(parsed, analysis_context, {e.id: e for e in evidence})
        if not workbench_source_sets(parsed, resolved).issubset(sources):
            if report_mode:
                diagnostics["workbench_source_note"] = "resolved_tool_source_differs_from_task_sources"
            else:
                raise ValueError("compiler_source_not_in_requirement")
        diagnostics["workbench_source_sets"] = sorted(workbench_source_sets(parsed, resolved))
        diagnostics["semantic_contract"] = {"resolved_fields": fields}
        return parsed.model_dump(mode="json")

    @classmethod
    def _canonical_scope_with_execution_refs(
        cls,
        raw_scope: list[dict[str, Any]],
        requirement_scope: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        literal_scope = [
            item for item in raw_scope if not item.get("value_from_evidence")
        ]
        execution_refs = [
            item for item in raw_scope if item.get("value_from_evidence")
        ]
        execution_fields = {
            str(item.get("field_concept") or "")
            for item in execution_refs
        }
        effective_requirement_scope = [
            item
            for item in requirement_scope
            if str(item.get("field_concept") or "") not in execution_fields
        ]
        literal_keys = {cls._scope_key(item) for item in literal_scope}
        requirement_keys = {cls._scope_key(item) for item in requirement_scope}
        if literal_keys and not requirement_keys:
            raise ValueError("compiler_scope_not_in_requirement")
        if literal_keys and literal_keys != requirement_keys:
            # A subset is harmless: the requirement filters are merged in below,
            # so the executed scope still equals the requirement. Extra literals
            # narrow the fact domain beyond what the user asked for and stay a
            # hard error because they silently under-count.
            extra_literals = literal_keys - requirement_keys
            if extra_literals or not ASSISTANT_GATES_SOFT:
                raise ValueError("compiler_scope_requirement_conflict")
        return cls._merge_scopes(execution_refs, effective_requirement_scope)

    @staticmethod
    def _scope_key(item: dict[str, Any]) -> str:
        return json.dumps(
            {
                "field_concept": item.get("field_concept"),
                "operator": item.get("operator") or "eq",
                "value": item.get("value"),
            },
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )

    @classmethod
    def _merge_scopes(
        cls,
        base: list[dict[str, Any]],
        common: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        eq_values: dict[str, str] = {}
        for item in [*base, *common]:
            field = str(item.get("field_concept") or "")
            operator = str(item.get("operator") or "eq")
            value_key = json.dumps(
                item.get("value"),
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
            if operator == "eq" and not item.get("value_from_evidence"):
                previous = eq_values.get(field)
                if previous is not None and previous != value_key:
                    raise ValueError("compiler_conflicting_scope_values")
                eq_values[field] = value_key
            filter_key = json.dumps(
                item,
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
            if filter_key in seen:
                continue
            seen.add(filter_key)
            merged.append(item)
        return merged

    def _semantic_fields(
        self,
        intent: ToolIntent,
        raw: dict[str, Any],
        task: Task | None,
        diagnostics: dict[str, Any],
        *,
        report_mode: bool = False,
    ) -> tuple[str, ...]:
        spec = TOOL_SPEC_REGISTRY.require(intent.tool)
        task_fields = tuple(dict.fromkeys(
            field
            for requirement in (
                task.requirements.answer_requirements if task is not None else ()
            )
            for field in requirement.field_concepts
        ))
        scope_fields = tuple(dict.fromkeys(
            scope.field_concept
            for requirement in (
                task.requirements.answer_requirements if task is not None else ()
            )
            for scope in (
                *requirement.scope,
                *(item for group in requirement.scope_groups for item in group),
            )
        ))
        declared_fields = self._declared_primary_fields(intent.tool, raw)
        grounding = self._is_grounding_tool(intent.tool)
        compatible_scope_fields: tuple[str, ...] = ()
        if grounding:
            allowed_roles = set(
                TOOL_SPEC_REGISTRY.semantic_field_slot(intent.tool).allowed_roles
            )
            compatible_scope_fields = tuple(
                field
                for field in scope_fields
                if allowed_roles.intersection(self.catalog.fields[field].roles)
            )
            compatible_mapping_fields = tuple(dict.fromkeys(
                field
                for requirement in (
                    task.requirements.answer_requirements
                    if task is not None
                    else ()
                )
                if requirement.kind == "canonical_mapping"
                for field in requirement.field_concepts
                if allowed_roles.intersection(self.catalog.fields[field].roles)
            ))
            contract_fields = (
                compatible_scope_fields
                or compatible_mapping_fields
                or declared_fields
            )
        else:
            contract_fields = (
                declared_fields
                if report_mode and declared_fields
                else scope_fields
                if spec.capabilities[0] == "field_count" and not task_fields
                else task_fields
            )
        task_domains = tuple(dict.fromkeys(
            domain
            for requirement in (
                task.requirements.answer_requirements if task is not None else ()
            )
            for domain in requirement.field_domains
        ))
        if contract_fields and declared_fields and not set(declared_fields).issubset(contract_fields):
            raise ValueError("compiler_semantic_field_conflict")
        field_slot = TOOL_SPEC_REGISTRY.semantic_field_slot(intent.tool)
        if (
            field_slot is not None
            and field_slot.cardinality != "zero_or_more"
            and not contract_fields
            and not (task_domains and not grounding)
            and not (report_mode and declared_fields)
        ):
            raise ValueError("compiler_missing_task_field_contract")
        if task_domains and not grounding and not (report_mode and declared_fields):
            if field_slot is None:
                raise ValueError("compiler_semantic_field_conflict")
            table_group = self.table_group(raw.get("table_group") or "all_rnai_tables")
            domain_fields = self.catalog.fields_for_domains(
                task_domains,
                capability=field_slot.domain_capability,
                table_group=table_group,
            )
            if not domain_fields:
                raise ValueError("compiler_semantic_domain_unresolved")
            narrowing = contract_fields or declared_fields
            if narrowing:
                if not set(narrowing).issubset(domain_fields):
                    raise ValueError("compiler_semantic_field_conflict")
                fields = tuple(dict.fromkeys(narrowing))
            else:
                fields = domain_fields
        else:
            fields = contract_fields or declared_fields
        diagnostics["semantic_contract"] = {
            "mode": (
                "semantic_domain" if task_domains and not grounding else
                "explicit" if contract_fields else
                "operation_only"
            ),
            "operation": spec.capabilities[0],
            "resolved_fields": list(fields),
            "field_source": (
                "task_scope"
                if grounding and compatible_scope_fields
                else "task_requirement"
                if contract_fields
                else "semantic_domain"
                if task_domains and not grounding
                else "declared_argument"
                if declared_fields
                else "none"
            ),
        }
        return fields

    @staticmethod
    def _declared_primary_fields(tool: str, params: dict[str, Any]) -> tuple[str, ...]:
        slot = TOOL_SPEC_REGISTRY.semantic_field_slot(tool)
        if slot is None:
            return ()
        result: list[str] = []
        for parameter in slot.parameter_names:
            value = params.get(parameter)
            if isinstance(value, str) and value:
                result.append(value)
            elif isinstance(value, (list, tuple)):
                result.extend(str(item) for item in value if str(item))
        return tuple(dict.fromkeys(result))

    @staticmethod
    def _apply_semantic_fields(tool: str, params: dict[str, Any], fields: tuple[str, ...]) -> None:
        if not fields:
            return
        slot = TOOL_SPEC_REGISTRY.semantic_field_slot(tool)
        if slot is None:
            raise ValueError("compiler_semantic_field_conflict")
        count = len(fields)
        cardinality_valid = {
            "one": count == 1,
            "zero_or_more": True,
            "one_or_more": count >= 1,
            "exactly_two": count == 2,
            "at_least_three": count >= 3,
        }.get(slot.cardinality, False)
        if not cardinality_valid:
            raise ValueError("compiler_semantic_domain_ambiguous")
        for parameter in slot.parameter_names:
            params.pop(parameter, None)
        if len(slot.parameter_names) > 1 and count == 1:
            params[slot.parameter_names[0]] = fields[0]
        elif slot.cardinality == "one":
            params[slot.parameter_names[0]] = fields[0]
        else:
            params[slot.parameter_names[-1]] = list(fields)

    def scope(
        self,
        raw: Any,
        intent_evidence_ids: dict[str, str],
        evidence: list[EvidenceItem],
        intent_tools: dict[str, str],
    ) -> list[dict[str, Any]]:
        if raw in (None, "", (), []):
            return []
        if not isinstance(raw, list):
            raise ValueError("compiler_invalid_scope")
        result = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("compiler_invalid_scope")
            if not item:
                continue
            normalized = dict(item)
            if "value_origin" in normalized or "value_match_mode" in normalized:
                raise ValueError("compiler_invalid_intent_shape")
            unknown = sorted(set(normalized) - set(ScopeFilter.model_fields) - {"value_from"})
            if unknown:
                raise ValueError("compiler_invalid_intent_shape")
            field = normalized.get("field_concept")
            if not field:
                raise ValueError("compiler_invalid_scope")
            normalized["field_concept"] = self.field(field)
            normalized["operator"] = str(normalized.get("operator") or "eq")
            if normalized.get("value_from_evidence"):
                raise ValueError("compiler_invalid_intent_shape")
            if normalized.get("value_from"):
                normalized["value_from_evidence"] = self._value_ref(
                    normalized.pop("value_from"),
                    intent_evidence_ids,
                    evidence,
                    intent_tools,
                    accepted_cardinalities=(
                        ("many",)
                        if normalized["operator"] == "in"
                        else ("one",)
                    ),
                )
                normalized["value_origin"] = normalized["value_from_evidence"]["evidence_id"]
                if normalized["value_from_evidence"]["cardinality"] == "many":
                    normalized["value_match_mode"] = "exact_set"
            result.append({k: v for k, v in normalized.items() if k in ScopeFilter.model_fields})
        return result

    def compare_scopes(
        self,
        raw: Any,
        intent_evidence_ids: dict[str, str],
        evidence: list[EvidenceItem],
        intent_tools: dict[str, str],
    ) -> list[list[dict[str, Any]]]:
        if raw in (None, "", (), []):
            return []
        if not isinstance(raw, list):
            raise ValueError("compiler_invalid_scope")
        if raw and all(isinstance(item, dict) for item in raw):
            # A flat list of scope items means "one group per item".
            raw = [[item] for item in raw]
        result = []
        for item in raw:
            if not isinstance(item, list):
                raise ValueError("compiler_invalid_scope")
            result.append(self.scope(item, intent_evidence_ids, evidence, intent_tools))
        return result

    def field(self, value: Any) -> str:
        raw = str(value or "").strip()
        if raw in self.catalog.fields:
            return raw
        key = self._norm(raw)
        if key in self.field_aliases:
            return self.field_aliases[key]
        raise ValueError("compiler_invalid_field")

    def table_group(self, value: Any) -> str:
        raw = str(value or "").strip()
        if raw in self.catalog.table_groups:
            return raw
        key = self._norm(raw)
        if key in self.table_group_aliases:
            return self.table_group_aliases[key]
        raise ValueError("compiler_invalid_table_group")

    @staticmethod
    def _norm(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", value.lower())

    @staticmethod
    def _evidence_id(value: str, intent_evidence_ids: dict[str, str]) -> str:
        return intent_evidence_ids.get(value, value)

    @staticmethod
    def _bounded_limit(value: Any, diagnostics: dict[str, Any], policy_key: str) -> int:
        try:
            requested_limit = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("compiler_invalid_intent_shape") from exc
        effective_limit = max(1, requested_limit)
        if requested_limit != effective_limit:
            diagnostics[policy_key] = {
                "requested_limit": requested_limit,
                "effective_limit": effective_limit,
                "policy": "clamped",
            }
        return effective_limit

    @staticmethod
    def _bounded_offset(value: Any, diagnostics: dict[str, Any]) -> int:
        try:
            requested_offset = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("compiler_invalid_intent_shape") from exc
        effective_offset = max(0, requested_offset)
        if requested_offset != effective_offset:
            diagnostics["offset_policy"] = {
                "requested_offset": requested_offset,
                "effective_offset": effective_offset,
                "policy": "clamped",
            }
        return effective_offset

    def _value_ref(
        self,
        raw: Any,
        intent_evidence_ids: dict[str, str],
        evidence_items: list[EvidenceItem],
        intent_tools: dict[str, str],
        *,
        accepted_cardinalities: tuple[str, ...],
    ) -> dict[str, Any]:
        if isinstance(raw, str):
            raise ValueError("compiler_invalid_intent_shape")
        if not isinstance(raw, dict):
            raise ValueError("compiler_unknown_dependency")
        source_ref = raw.get("evidence_id") or raw.get("tool_intent_id")
        if not source_ref and raw.get("source"):
            # Tolerate the short form the model occasionally emits. It must still
            # resolve to a planned intent or an already-produced evidence id;
            # anything else stays an error.
            candidate = str(raw.get("source") or "").strip()
            if candidate and candidate in intent_tools:
                source_ref = candidate
            elif candidate and any(item.id == candidate for item in evidence_items):
                source_ref = candidate
            elif candidate and candidate in set(intent_evidence_ids.values()):
                source_ref = candidate
        if not source_ref:
            raise ValueError("compiler_unknown_dependency")
        evidence_id = self._evidence_id(str(source_ref), intent_evidence_ids)
        if raw.get("path"):
            raise ValueError("compiler_invalid_intent_shape")
        output = str(raw.get("output") or "canonical_value")
        output_slot = self._resolve_output_slot(
            str(source_ref),
            output,
            evidence_id,
            evidence_items,
            intent_tools,
        )
        if output_slot.cardinality not in accepted_cardinalities:
            raise ValueError("compiler_value_cardinality_mismatch")
        return {
            "evidence_id": evidence_id,
            "path": output_slot.path,
            "cardinality": output_slot.cardinality,
        }

    def _validate_slots(self, tool: str, raw: dict[str, Any]) -> None:
        unknown = TOOL_SPEC_REGISTRY.validate_intent(tool, raw)
        if unknown:
            raise ValueError("compiler_invalid_intent_shape")

    def _resolve_output_slot(
        self,
        source_ref: str,
        output: str,
        evidence_id: str,
        evidence_items: list[EvidenceItem],
        intent_tools: dict[str, str],
    ):
        source_tool = intent_tools.get(source_ref)
        if not source_tool:
            source_tool = next((item.tool for item in evidence_items if item.id == evidence_id), "")
        if not source_tool or TOOL_SPEC_REGISTRY.get(source_tool) is None:
            raise ValueError("compiler_unknown_dependency")
        selected = TOOL_SPEC_REGISTRY.output_slot(source_tool, output)
        if not selected:
            raise ValueError("compiler_invalid_intent_shape")
        return selected
