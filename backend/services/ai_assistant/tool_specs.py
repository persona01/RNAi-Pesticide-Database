from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import TOOL_PARAM_MODELS
from .workbench_tool_contracts import register_workbench_tool_contracts

register_workbench_tool_contracts()
from .planner_intent_contract import (
    ArgumentSlotSpec,
    FieldSlotSpec,
    OutputSlotSpec,
    planner_tool_card,
    slot_placement,
    tool_argument_slots,
)


ALL_FIELD_ROLES = ("entity", "gene", "enum", "reference", "text", "value", "effect")


def argument_slots(
    *,
    required: tuple[str, ...] = (),
    optional: tuple[str, ...] = (),
    defaults: dict[str, Any] | None = None,
) -> tuple[ArgumentSlotSpec, ...]:
    default_values = dict(defaults or {})
    names = tuple(dict.fromkeys((*required, *optional, *default_values)))
    return tuple(
        ArgumentSlotSpec(
            name=name,
            placement=slot_placement(name),
            required=name in required and name not in default_values,
            defaulted=name in default_values,
            default_value=default_values.get(name),
            ref_position="top_level" if name == "value_from" else "none",
        )
        for name in names
    )


def field_slot(
    name: str,
    *parameter_names: str,
    cardinality: str = "one",
    roles: tuple[str, ...] = ALL_FIELD_ROLES,
    domain_capability: str = "projection",
    semantic_target: bool = False,
) -> FieldSlotSpec:
    return FieldSlotSpec(
        name=name,
        parameter_names=tuple(parameter_names),
        cardinality=cardinality,
        allowed_roles=roles,
        domain_capability=domain_capability,
        semantic_target=semantic_target,
    )


@dataclass(frozen=True)
class ToolSpec:
    name: str
    purpose: str
    use_when: tuple[str, ...] = ()
    do_not_use_when: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    blocked_capabilities: tuple[str, ...] = ()
    argument_slots: tuple[ArgumentSlotSpec, ...] = ()
    field_slots: tuple[FieldSlotSpec, ...] = ()
    output_slots: dict[str, OutputSlotSpec] | None = None
    reference_input_cardinalities: dict[str, tuple[str, ...]] | None = None

    def planner_card(self) -> dict[str, Any]:
        return planner_tool_card(self)


class ToolSpecRegistry:
    def __init__(self, specs: dict[str, ToolSpec]):
        self._specs = dict(specs)

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))

    def get(self, tool: str) -> ToolSpec | None:
        return self._specs.get(tool)

    def require(self, tool: str) -> ToolSpec:
        spec = self.get(tool)
        if spec is None:
            raise ValueError(f"invalid tool: {tool}")
        return spec

    def planner_cards(self) -> dict[str, dict[str, Any]]:
        return {name: self._specs[name].planner_card() for name in self.names()}

    def validate_intent(self, tool: str, params: dict[str, Any]) -> tuple[str, ...]:
        allowed = {slot.name for slot in tool_argument_slots(self.require(tool))} | {"table_group"}
        return tuple(sorted(set(params) - allowed))

    def argument_names(self, tool: str) -> tuple[str, ...]:
        return tuple(slot.name for slot in tool_argument_slots(self.require(tool)))

    def all_argument_names(self) -> tuple[str, ...]:
        return tuple(sorted({
            slot.name
            for spec in self._specs.values()
            for slot in spec.argument_slots
        }))

    def tools_with_argument(self, argument: str) -> frozenset[str]:
        return frozenset(
            name
            for name, spec in self._specs.items()
            if argument in {slot.name for slot in spec.argument_slots}
        )

    def output_slot(self, tool: str, semantic_output: str) -> OutputSlotSpec | None:
        return (self.require(tool).output_slots or {}).get(semantic_output)

    def reference_input_cardinalities(
        self,
        tool: str,
        argument: str,
    ) -> tuple[str, ...]:
        return (
            self.require(tool).reference_input_cardinalities or {}
        ).get(argument, ("one",))

    def result_shape(self, tool: str) -> str:
        try:
            return TOOL_RESULT_SHAPES[tool]
        except KeyError as exc:
            raise ValueError(f"tool has no result shape: {tool}") from exc

    def allowed_roles(self, tool: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(
            role
            for slot in self.require(tool).field_slots
            for role in slot.allowed_roles
        ))

    def semantic_field_slot(self, tool: str) -> FieldSlotSpec | None:
        candidates = [
            slot for slot in self.require(tool).field_slots if slot.semantic_target
        ]
        if len(candidates) > 1:
            raise ValueError(f"tool has multiple semantic field targets: {tool}")
        return candidates[0] if candidates else None

    def semantic_fields_declared(
        self,
        tool: str,
        params: dict[str, Any],
    ) -> bool:
        slot = self.semantic_field_slot(tool)
        if slot is None:
            return True
        values = [
            item
            for parameter in slot.parameter_names
            for item in (
                [params.get(parameter)]
                if isinstance(params.get(parameter), str)
                else list(params.get(parameter) or ())
                if isinstance(params.get(parameter), (list, tuple))
                else []
            )
            if str(item)
        ]
        count = len(values)
        return {
            "one": count == 1,
            "zero_or_more": True,
            "one_or_more": count >= 1,
            "exactly_two": count == 2,
            "at_least_three": count >= 3,
        }.get(slot.cardinality, False)

    def defaults(self, tool: str) -> dict[str, Any]:
        return {
            slot.name: slot.default_value
            for slot in self.require(tool).argument_slots
            if slot.defaulted
        }

    def validate_field_contract(
        self,
        tool: str,
        params: dict[str, Any],
        roles_by_concept: dict[str, tuple[str, ...]],
    ) -> tuple[tuple[str, str], ...]:
        errors: list[tuple[str, str]] = []
        for slot in self.require(tool).field_slots:
            values: list[str] = []
            used_parameters: list[str] = []
            for parameter in slot.parameter_names:
                value = params.get(parameter)
                if isinstance(value, str) and value:
                    values.append(value)
                    used_parameters.append(parameter)
                elif isinstance(value, (list, tuple)) and value:
                    values.extend(str(item) for item in value if str(item))
                    used_parameters.append(parameter)
            if len(used_parameters) > 1:
                errors.append((slot.name, "multiple_field_representations"))
                continue
            count = len(values)
            valid_count = {
                "one": count == 1,
                "zero_or_more": True,
                "one_or_more": count >= 1,
                "exactly_two": count == 2,
                "at_least_three": count >= 3,
            }.get(slot.cardinality, False)
            if not valid_count:
                errors.append((slot.name, "invalid_field_cardinality"))
            allowed_roles = set(slot.allowed_roles)
            for concept in values:
                roles = set(roles_by_concept.get(concept, ()))
                if not roles or (
                    allowed_roles and not allowed_roles.intersection(roles)
                ):
                    errors.append((slot.name, "invalid_field_role"))
        return tuple(errors)

    def bound_field_concepts(
        self,
        tool: str,
        params: dict[str, Any],
        *,
        include_scope: bool = True,
    ) -> tuple[str, ...]:
        """Read logical fields solely through the tool's declared field slots."""

        concepts: list[str] = []
        for slot in self.require(tool).field_slots:
            for parameter in slot.parameter_names:
                value = params.get(parameter)
                if isinstance(value, str) and value:
                    concepts.append(value)
                elif isinstance(value, (list, tuple)):
                    concepts.extend(str(item) for item in value if str(item))
        if include_scope:
            scope_groups = [
                params.get("scope") or (),
                *(params.get("scopes") or ()),
            ]
            for scope in scope_groups:
                for item in scope:
                    if not isinstance(item, dict):
                        continue
                    concept = str(item.get("field_concept") or "")
                    if concept:
                        concepts.append(concept)
        return tuple(dict.fromkeys(concepts))


TOOL_SPECS: dict[str, ToolSpec] = {
    "material_evidence_query": ToolSpec(
        name="material_evidence_query", purpose="Read only selected report materials",
        capabilities=("graph_evidence",),
        argument_slots=argument_slots(required=("material_ids",),
            optional=("field_concepts",), defaults={"offset": 0, "limit": 20}),
        output_slots={"evidence_units": OutputSlotSpec("rows", "many")},
    ),
    "sequence_similarity_search": ToolSpec(
        name="sequence_similarity_search", purpose="Compare referenced sequences in an explicit candidate scope",
        capabilities=("graph_evidence",),
        argument_slots=argument_slots(required=("query_evidence_id", "query_unit_id"),
            optional=("candidate_refs", "table_group", "sequence_target", "match_score",
                      "mismatch_penalty", "gap_open", "gap_extend"), defaults={"limit": 20}),
        output_slots={"evidence_units": OutputSlotSpec("rows", "many")},
    ),
    "table_summary": ToolSpec(
        name="table_summary", purpose="Count, range or group confirmed columns of a selected table",
        capabilities=("graph_evidence",),
        argument_slots=argument_slots(required=("material_id", "operation"),
            optional=("field", "group_by"), defaults={"limit": 20}),
        output_slots={"evidence_units": OutputSlotSpec("rows", "many")},
    ),
    "graph_evidence_query": ToolSpec(
        name="graph_evidence_query",
        purpose="Read published public RNAi evidence using a registered graph path and known object references",
        use_when=("trace evidence, conditions, outcomes or sources from known public graph object references",),
        do_not_use_when=("private Reader workspace", "research hypotheses", "arbitrary SQL, Cypher or paths", "unknown anchor IDs"),
        capabilities=("graph_evidence",),
        argument_slots=argument_slots(
            required=("anchor_refs", "target_type", "path_template_id"),
            optional=("scope",),
            defaults={"anchor_operator": "all", "limit": 20, "offset": 0},
        ),
        output_slots={
            "evidence_units": OutputSlotSpec("expansion.evidence_units", "many"),
            "object_refs": OutputSlotSpec("expansion.evidence_units.*.subject_ref", "many"),
            "rows": OutputSlotSpec("rows", "many"),
        },
    ),
    "entity_value_search": ToolSpec(
        name="entity_value_search",
        purpose="canonicalize entity value",
        use_when=("common names", "non-English species names", "aliases", "uncertain entity values"),
        do_not_use_when=("exact Latin binomial species is already provided for a simple single-tool query",),
        capabilities=("ground_entity",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept", "query"),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", roles=("entity",),
            domain_capability="ground_entity", semantic_target=True,
        ),),
        output_slots={
            "canonical_value": OutputSlotSpec("canonical_candidates.0.value", "one"),
            "canonical_values": OutputSlotSpec("canonical_candidates.*.value", "many"),
        },
    ),
    "gene_value_search": ToolSpec(
        name="gene_value_search",
        purpose="canonicalize gene value",
        use_when=("gene aliases", "abbreviations", "gene families", "uncertain gene values"),
        do_not_use_when=("ranking popular genes",),
        capabilities=("ground_gene",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept", "query"),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", roles=("gene",),
            domain_capability="ground_gene", semantic_target=True,
        ),),
        output_slots={
            "canonical_value": OutputSlotSpec("canonical_candidates.0.value", "one"),
            "canonical_values": OutputSlotSpec("canonical_candidates.*.value", "many"),
        },
    ),
    "enum_value_search": ToolSpec(
        name="enum_value_search",
        purpose="canonicalize uncertain enum label",
        use_when=("uncertain category labels", "ambiguous qualitative labels", "user wording may not match stored enum"),
        do_not_use_when=("distribution or ranking of categories", "exact canonical enum literal", "known RNA type such as dsRNA/siRNA/miRNA"),
        capabilities=("ground_enum",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept", "query"),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", roles=("enum",),
            domain_capability="ground_enum", semantic_target=True,
        ),),
        output_slots={
            "canonical_value": OutputSlotSpec("canonical_candidates.0.value", "one"),
            "canonical_values": OutputSlotSpec("canonical_candidates.*.value", "many"),
        },
    ),
    "reference_value_search": ToolSpec(
        name="reference_value_search",
        purpose="canonicalize reference value",
        use_when=("known reference", "publication identifier", "publication text used as value"),
        do_not_use_when=("free-text search in reference field",),
        capabilities=("ground_reference",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept", "query"),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", roles=("reference",),
            domain_capability="ground_reference", semantic_target=True,
        ),),
        output_slots={
            "canonical_value": OutputSlotSpec("canonical_candidates.0.value", "one"),
            "canonical_values": OutputSlotSpec("canonical_candidates.*.value", "many"),
        },
    ),
    "rows_by_entity": ToolSpec(
        name="rows_by_entity",
        purpose="rows for confirmed entity",
        use_when=("specific accepted entity value needs row evidence",),
        do_not_use_when=("ranking", "distribution", "numeric effect extraction"),
        capabilities=("entity_rows",),
        blocked_capabilities=("rank", "distribution", "effect", "compare_count", "compare_distribution"),
        argument_slots=argument_slots(
            optional=("scope", "field_concepts"),
            defaults={"limit": 20, "offset": 0},
        ),
        field_slots=(field_slot(
            "projection", "field_concepts", cardinality="zero_or_more",
            semantic_target=True,
        ),),
        output_slots={
            "rows": OutputSlotSpec("rows", "many"),
            "record_ids": OutputSlotSpec("rows.*.id", "many"),
        },
    ),
    "rows_by_filters": ToolSpec(
        name="rows_by_filters",
        purpose="rows matching scope",
        use_when=("show records", "inspect details after values are grounded"),
        do_not_use_when=("numeric or qualitative effect interpretation", "value ranking", "distribution"),
        capabilities=("filtered_rows",),
        blocked_capabilities=("rank", "distribution", "effect", "compare_count", "compare_distribution"),
        argument_slots=argument_slots(
            optional=("scope", "field_concepts"),
            defaults={"limit": 20, "offset": 0},
        ),
        field_slots=(field_slot(
            "projection", "field_concepts", cardinality="zero_or_more",
            semantic_target=True,
        ),),
        output_slots={
            "rows": OutputSlotSpec("rows", "many"),
            "record_ids": OutputSlotSpec("rows.*.id", "many"),
        },
    ),
    "text_field_search": ToolSpec(
        name="text_field_search",
        purpose="search explicit text fields or a compiler-resolved semantic field domain",
        use_when=("reference", "notes", "sequence", "named text field", "semantic text domain"),
        do_not_use_when=("genes", "species", "ranking", "distribution", "arbitrary whole-table text search"),
        capabilities=("text",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution"),
        argument_slots=argument_slots(
            required=("query",),
            optional=("field_concept", "field_concepts", "scope"),
            defaults={"limit": 20, "offset": 0},
        ),
        field_slots=(field_slot(
            "search", "field_concept", "field_concepts",
            cardinality="one_or_more", roles=("text", "effect"),
            domain_capability="text_search", semantic_target=True,
        ),),
        output_slots={
            "rows": OutputSlotSpec("rows", "many"),
            "record_ids": OutputSlotSpec("rows.*.id", "many"),
            "matched_rows": OutputSlotSpec("rows", "many"),
            "matched_values": OutputSlotSpec("rows.*.matched_text", "many"),
        },
    ),
    "count_records": ToolSpec(
        name="count_records",
        purpose="count scoped records",
        use_when=("how many records under a scope",),
        do_not_use_when=("specific field=value count without field/value", "ranking"),
        capabilities=("count",),
        argument_slots=argument_slots(
            optional=("scope",),
            defaults={"limit": 20},
        ),
    ),
    "count_by_field_value": ToolSpec(
        name="count_by_field_value",
        purpose="count exact field value",
        use_when=("specific field=value count",),
        do_not_use_when=("top/rank/frequent values", "distribution"),
        capabilities=("field_count",),
        argument_slots=argument_slots(
            required=("field_concept",),
            optional=("value", "value_from", "scope"),
            defaults={"limit": 20},
        ),
        reference_input_cardinalities={"value_from": ("one",)},
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
    ),
    "count_non_empty_field": ToolSpec(
        name="count_non_empty_field",
        purpose="count non-empty field",
        use_when=("coverage/completeness of a field",),
        do_not_use_when=("field value ranking", "exact value count"),
        capabilities=("presence_count",),
        argument_slots=argument_slots(
            required=("field_concept",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
    ),
    "count_distinct_values": ToolSpec(
        name="count_distinct_values",
        purpose="count distinct field values",
        use_when=("how many unique values/categories",),
        do_not_use_when=("list top values", "distribution"),
        capabilities=("distinct",),
        argument_slots=argument_slots(
            required=("field_concept",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
    ),
    "top_values": ToolSpec(
        name="top_values",
        purpose="rank frequent field values",
        use_when=("top", "rank", "most common", "popular", "frequent values"),
        do_not_use_when=("specific value count", "category distribution", "co-occurrence"),
        capabilities=("rank",),
        blocked_capabilities=("distribution", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
        output_slots={
            "ranked_value": OutputSlotSpec("ranked_items.0.value", "one"),
            "ranked_values": OutputSlotSpec("ranked_items.*.value", "many"),
        },
    ),
    "value_distribution": ToolSpec(
        name="value_distribution",
        purpose="field value distribution",
        use_when=("distribution", "breakdown", "shares of categories"),
        do_not_use_when=("top-N ranking", "exact value count"),
        capabilities=("distribution",),
        blocked_capabilities=("rank", "pair", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("field_concept",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
        output_slots={
            "category_value": OutputSlotSpec("distribution_items.0.value", "one"),
            "category_values": OutputSlotSpec("distribution_items.*.value", "many"),
        },
    ),
    "grouped_top_values": ToolSpec(
        name="grouped_top_values",
        purpose="rank field values within groups",
        use_when=("for each", "within each group", "per bucket", "most common by group"),
        do_not_use_when=("single-field ranking", "single-field distribution", "pair association"),
        capabilities=("group_rank",),
        blocked_capabilities=("pair", "distribution", "compare_count", "compare_distribution", "effect"),
        argument_slots=argument_slots(
            required=("group_field_concept", "rank_field_concept"),
            optional=("scope",),
            defaults={"group_limit": 5, "rank_limit": 5},
        ),
        field_slots=(
            field_slot("group", "group_field_concept"),
            field_slot("rank", "rank_field_concept"),
        ),
    ),
    "field_pair_counts": ToolSpec(
        name="field_pair_counts",
        purpose="count two-field pairs",
        use_when=("co-occur", "associated with", "cross-tab between two fields"),
        do_not_use_when=("single-field ranking", "single-field distribution"),
        capabilities=("pair",),
        argument_slots=argument_slots(
            required=("field_concepts",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "pair", "field_concepts", cardinality="exactly_two",
            semantic_target=True,
        ),),
    ),
    "field_presence_summary": ToolSpec(
        name="field_presence_summary",
        purpose="field presence summary",
        use_when=("data completeness", "field availability"),
        do_not_use_when=("query content values",),
        capabilities=("presence_summary",),
        argument_slots=argument_slots(
            required=("field_concepts",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "fields", "field_concepts", cardinality="one_or_more",
            semantic_target=True,
        ),),
    ),
    "field_tuple_counts": ToolSpec(
        name="field_tuple_counts",
        purpose="count field tuples",
        use_when=("co-occur across three or more fields", "multi-field tuple counts"),
        do_not_use_when=("single-field ranking", "pair association",),
        capabilities=("tuple_count",),
        argument_slots=argument_slots(
            required=("field_concepts",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "tuple", "field_concepts", cardinality="at_least_three",
            semantic_target=True,
        ),),
    ),
    "field_tuple_distribution": ToolSpec(
        name="field_tuple_distribution",
        purpose="distribution of field tuples",
        use_when=("multi-field tuple distribution", "share across three or more fields"),
        do_not_use_when=("single-field ranking", "pair association",),
        capabilities=("tuple_distribution",),
        argument_slots=argument_slots(
            required=("field_concepts",),
            optional=("scope",),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "tuple", "field_concepts", cardinality="at_least_three",
            semantic_target=True,
        ),),
    ),
    "compare_count_between_scopes": ToolSpec(
        name="compare_count_between_scopes",
        purpose="compare counts by scope",
        use_when=("compare how many records between two groups",),
        do_not_use_when=("distribution comparison",),
        capabilities=("compare_count",),
        argument_slots=argument_slots(
            required=("scopes",),
            defaults={"limit": 20},
        ),
    ),
    "compare_distribution_between_scopes": ToolSpec(
        name="compare_distribution_between_scopes",
        purpose="compare distribution by scope",
        use_when=("compare category distribution between groups",),
        do_not_use_when=("simple count comparison",),
        capabilities=("compare_distribution",),
        argument_slots=argument_slots(
            required=("field_concept", "scopes"),
            defaults={"limit": 20},
        ),
        field_slots=(field_slot(
            "primary", "field_concept", semantic_target=True,
        ),),
    ),
    "effect_numeric_extract": ToolSpec(
        name="effect_numeric_extract",
        purpose="extract RNAi effect evidence",
        use_when=(
            "RNAi effect", "knockdown", "mortality", "LC50", "effect strength",
            "target direction evidence", "qualitative effect text with or without a parsed number",
        ),
        do_not_use_when=("generic row lookup",),
        capabilities=("effect",),
        blocked_capabilities=("rank", "distribution", "pair", "compare_count", "compare_distribution", "rows"),
        argument_slots=argument_slots(
            optional=("effect_fields", "scope"),
            defaults={
                "effect_fields": (
                    "knockdown_efficiency",
                    "phenotypic_result",
                    "rnai_efficiency_on_phenotype",
                ),
                "limit": 20,
            },
        ),
        field_slots=(field_slot(
            "effect", "effect_fields", cardinality="one_or_more",
            roles=("effect",), domain_capability="effect", semantic_target=True,
        ),),
    ),
}

TOOL_RESULT_SHAPES: dict[str, str] = {
    "material_evidence_query": "workbench_evidence_page",
    "sequence_similarity_search": "workbench_evidence_page",
    "table_summary": "workbench_evidence_page",
    "graph_evidence_query": "graph_evidence_page",
    "entity_value_search": "canonical_candidates",
    "gene_value_search": "canonical_candidates",
    "enum_value_search": "canonical_candidates",
    "reference_value_search": "canonical_candidates",
    "rows_by_entity": "rows_page",
    "rows_by_filters": "rows_page",
    "text_field_search": "text_matches_page",
    "count_records": "count_summary",
    "count_by_field_value": "field_count",
    "count_non_empty_field": "field_count",
    "count_distinct_values": "field_count",
    "top_values": "ranked_items",
    "value_distribution": "distribution_items",
    "grouped_top_values": "grouped_ranked_items",
    "field_pair_counts": "pair_counts",
    "field_presence_summary": "field_presence",
    "field_tuple_counts": "tuple_counts",
    "field_tuple_distribution": "tuple_distribution",
    "compare_count_between_scopes": "count_comparison",
    "compare_distribution_between_scopes": "distribution_comparison",
    "effect_numeric_extract": "effect_records",
}

TOOL_SPEC_REGISTRY = ToolSpecRegistry(TOOL_SPECS)


def assert_tool_spec_coverage() -> None:
    missing = sorted(set(TOOL_PARAM_MODELS) - set(TOOL_SPEC_REGISTRY.names()))
    extra = sorted(set(TOOL_SPEC_REGISTRY.names()) - set(TOOL_PARAM_MODELS))
    if missing or extra:
        raise ValueError(f"tool spec coverage mismatch: missing={missing}, extra={extra}")
    missing_shapes = sorted(
        set(TOOL_SPEC_REGISTRY.names()) - set(TOOL_RESULT_SHAPES)
    )
    extra_shapes = sorted(
        set(TOOL_RESULT_SHAPES) - set(TOOL_SPEC_REGISTRY.names())
    )
    if missing_shapes or extra_shapes:
        raise ValueError(
            "tool result-shape coverage mismatch: "
            f"missing={missing_shapes}, extra={extra_shapes}"
        )
    for tool in TOOL_SPEC_REGISTRY.names():
        spec = TOOL_SPEC_REGISTRY.require(tool)
        argument_names = {slot.name for slot in spec.argument_slots}
        if len(argument_names) != len(spec.argument_slots):
            raise ValueError(f"duplicate argument slot in tool contract: {tool}")
        field_parameters = {
            parameter
            for slot in spec.field_slots
            for parameter in slot.parameter_names
        }
        if not field_parameters.issubset(argument_names):
            raise ValueError(
                f"field slot absent from argument contract: {tool}: "
                f"{sorted(field_parameters - argument_names)}"
            )
        model_fields = set(TOOL_PARAM_MODELS[tool].model_fields)
        compiled_only = {"table_group", "value_origin", "value_from_evidence"}
        canonical_model_fields = (model_fields - compiled_only) | (
            {"value_from"} if "value_from_evidence" in model_fields else set()
        )
        if not canonical_model_fields.issubset(argument_names):
            raise ValueError(
                f"parameter model absent from tool contract: {tool}: "
                f"{sorted(canonical_model_fields - argument_names)}"
            )
