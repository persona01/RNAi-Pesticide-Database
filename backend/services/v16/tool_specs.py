from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import TOOL_PARAM_MODELS


@dataclass(frozen=True)
class ToolSpec:
    name: str
    purpose: str
    use_when: tuple[str, ...] = ()
    do_not_use_when: tuple[str, ...] = ()
    intent_slots: tuple[str, ...] = ()
    required_params: tuple[str, ...] = ()
    optional_params: tuple[str, ...] = ()
    output_paths: tuple[str, ...] = ()
    output_slots: dict[str, str] | None = None
    allowed_field_roles: tuple[str, ...] = ()
    default_params: dict[str, Any] | None = None

    def planner_card(self) -> dict[str, Any]:
        card = {
            "p": self.purpose,
            "in": self.intent_slots,
        }
        if self.output_slots:
            card["out"] = tuple(self.output_slots)
        return card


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
        allowed = set(self.require(tool).intent_slots)
        return tuple(sorted(set(params) - allowed))

    def output_slot(self, tool: str, semantic_output: str) -> str | None:
        return (self.require(tool).output_slots or {}).get(semantic_output)

    def allowed_roles(self, tool: str) -> tuple[str, ...]:
        return self.require(tool).allowed_field_roles

    def param_model(self, tool: str):
        return TOOL_PARAM_MODELS.get(tool)


TOOL_SPECS: dict[str, ToolSpec] = {
    "entity_value_search": ToolSpec(
        name="entity_value_search",
        purpose="canonicalize entity value",
        use_when=("common names", "non-English species names", "aliases", "uncertain entity values"),
        do_not_use_when=("exact Latin binomial species is already provided for a simple single-tool query",),
        intent_slots=("field_concept", "query", "scope", "limit"),
        required_params=("field_concept", "query"),
        optional_params=("scope", "limit"),
        output_paths=("candidates.0.value", "candidates.*.value"),
        output_slots={"canonical_value": "candidates.0.value", "canonical_values": "candidates.*.value"},
        allowed_field_roles=("entity",),
    ),
    "gene_value_search": ToolSpec(
        name="gene_value_search",
        purpose="canonicalize gene value",
        use_when=("gene aliases", "abbreviations", "gene families", "uncertain gene values"),
        do_not_use_when=("ranking popular genes",),
        intent_slots=("field_concept", "query", "scope", "limit"),
        required_params=("field_concept", "query"),
        optional_params=("scope", "limit"),
        output_paths=("candidates.0.value", "candidates.*.value"),
        output_slots={"canonical_value": "candidates.0.value", "canonical_values": "candidates.*.value"},
        allowed_field_roles=("gene",),
    ),
    "enum_value_search": ToolSpec(
        name="enum_value_search",
        purpose="canonicalize uncertain enum label",
        use_when=("uncertain category labels", "ambiguous qualitative labels", "user wording may not match stored enum"),
        do_not_use_when=("distribution or ranking of categories", "exact canonical enum literal", "known RNA type such as dsRNA/siRNA/miRNA"),
        intent_slots=("field_concept", "query", "scope", "limit"),
        required_params=("field_concept", "query"),
        optional_params=("scope", "limit"),
        output_paths=("candidates.0.value", "candidates.*.value"),
        output_slots={"canonical_value": "candidates.0.value", "canonical_values": "candidates.*.value"},
        allowed_field_roles=("enum",),
    ),
    "reference_value_search": ToolSpec(
        name="reference_value_search",
        purpose="canonicalize reference value",
        use_when=("known reference", "publication identifier", "publication text used as value"),
        do_not_use_when=("free-text search in reference field",),
        intent_slots=("field_concept", "query", "scope", "limit"),
        required_params=("field_concept", "query"),
        optional_params=("scope", "limit"),
        output_paths=("candidates.0.value", "candidates.*.value"),
        output_slots={"canonical_value": "candidates.0.value", "canonical_values": "candidates.*.value"},
        allowed_field_roles=("reference",),
    ),
    "rows_by_entity": ToolSpec(
        name="rows_by_entity",
        purpose="rows for confirmed entity",
        use_when=("specific accepted entity value needs row evidence",),
        do_not_use_when=("ranking", "distribution", "numeric effect extraction"),
        intent_slots=("scope", "field_concepts", "limit"),
        optional_params=("scope", "field_concepts", "limit"),
        output_slots={"rows": "rows"},
    ),
    "rows_by_filters": ToolSpec(
        name="rows_by_filters",
        purpose="rows matching scope",
        use_when=("show records", "inspect details after values are grounded"),
        do_not_use_when=("numeric or qualitative effect interpretation", "value ranking", "distribution"),
        intent_slots=("scope", "field_concepts", "limit"),
        optional_params=("scope", "field_concepts", "limit"),
        output_slots={"rows": "rows"},
    ),
    "text_field_search": ToolSpec(
        name="text_field_search",
        purpose="search named text field",
        use_when=("reference", "notes", "sequence", "LC50", "named text field explicitly requested"),
        do_not_use_when=("genes", "species", "ranking", "distribution", "arbitrary whole-table text search"),
        intent_slots=("field_concept", "query", "scope", "limit"),
        required_params=("field_concept", "query"),
        optional_params=("scope", "limit"),
        output_slots={"rows": "rows"},
    ),
    "count_records": ToolSpec(
        name="count_records",
        purpose="count scoped records",
        use_when=("how many records under a scope",),
        do_not_use_when=("specific field=value count without field/value", "ranking"),
        intent_slots=("scope", "limit"),
        optional_params=("scope", "limit"),
    ),
    "count_by_field_value": ToolSpec(
        name="count_by_field_value",
        purpose="count exact field value",
        use_when=("specific field=value count",),
        do_not_use_when=("top/rank/frequent values", "distribution"),
        intent_slots=("field_concept", "value", "value_from", "scope", "limit"),
        required_params=("field_concept", "value"),
        optional_params=("scope", "value_from", "limit"),
    ),
    "count_non_empty_field": ToolSpec(
        name="count_non_empty_field",
        purpose="count non-empty field",
        use_when=("coverage/completeness of a field",),
        do_not_use_when=("field value ranking", "exact value count"),
        intent_slots=("field_concept", "scope", "limit"),
        required_params=("field_concept",),
        optional_params=("scope", "limit"),
    ),
    "count_distinct_values": ToolSpec(
        name="count_distinct_values",
        purpose="count distinct field values",
        use_when=("how many unique values/categories",),
        do_not_use_when=("list top values", "distribution"),
        intent_slots=("field_concept", "scope", "limit"),
        required_params=("field_concept",),
        optional_params=("scope", "limit"),
    ),
    "top_values": ToolSpec(
        name="top_values",
        purpose="rank frequent field values",
        use_when=("top", "rank", "most common", "popular", "frequent values"),
        do_not_use_when=("specific value count", "category distribution", "co-occurrence"),
        intent_slots=("field_concept", "scope", "limit"),
        required_params=("field_concept",),
        optional_params=("scope", "limit"),
        output_paths=("ranked_items.0.value", "ranked_items.*.value"),
        output_slots={"ranked_value": "ranked_items.0.value", "ranked_values": "ranked_items.*.value"},
    ),
    "value_distribution": ToolSpec(
        name="value_distribution",
        purpose="field value distribution",
        use_when=("distribution", "breakdown", "shares of categories"),
        do_not_use_when=("top-N ranking", "exact value count"),
        intent_slots=("field_concept", "scope", "limit"),
        required_params=("field_concept",),
        optional_params=("scope", "limit"),
        output_paths=("distribution_items.0.value", "distribution_items.*.value"),
        output_slots={"category_value": "distribution_items.0.value", "category_values": "distribution_items.*.value"},
    ),
    "field_pair_counts": ToolSpec(
        name="field_pair_counts",
        purpose="count two-field pairs",
        use_when=("co-occur", "associated with", "cross-tab between two fields"),
        do_not_use_when=("single-field ranking", "single-field distribution"),
        intent_slots=("field_concepts", "scope", "limit"),
        required_params=("field_concepts",),
        optional_params=("scope", "limit"),
    ),
    "field_presence_summary": ToolSpec(
        name="field_presence_summary",
        purpose="field presence summary",
        use_when=("data completeness", "field availability"),
        do_not_use_when=("query content values",),
        intent_slots=("field_concepts", "scope", "limit"),
        required_params=("field_concepts",),
        optional_params=("scope", "limit"),
    ),
    "compare_count_between_scopes": ToolSpec(
        name="compare_count_between_scopes",
        purpose="compare counts by scope",
        use_when=("compare how many records between two groups",),
        do_not_use_when=("distribution comparison",),
        intent_slots=("scopes", "limit"),
        required_params=("scopes",),
        optional_params=("limit",),
    ),
    "compare_distribution_between_scopes": ToolSpec(
        name="compare_distribution_between_scopes",
        purpose="compare distribution by scope",
        use_when=("compare category distribution between groups",),
        do_not_use_when=("simple count comparison",),
        intent_slots=("field_concept", "scopes", "limit"),
        required_params=("field_concept", "scopes"),
        optional_params=("limit",),
    ),
    "effect_numeric_extract": ToolSpec(
        name="effect_numeric_extract",
        purpose="extract RNAi effect evidence",
        use_when=(
            "RNAi effect", "knockdown", "mortality", "LC50", "effect strength",
            "target direction evidence", "qualitative effect text with or without a parsed number",
        ),
        do_not_use_when=("generic row lookup",),
        intent_slots=("effect_fields", "scope", "limit"),
        required_params=("effect_fields",),
        optional_params=("scope", "limit"),
        default_params={"effect_fields": ("knockdown_efficiency", "phenotypic_result", "rnai_efficiency_on_phenotype")},
        allowed_field_roles=("effect",),
    ),
}

TOOL_SPEC_REGISTRY = ToolSpecRegistry(TOOL_SPECS)


def assert_tool_spec_coverage() -> None:
    missing = sorted(set(TOOL_PARAM_MODELS) - set(TOOL_SPEC_REGISTRY.names()))
    extra = sorted(set(TOOL_SPEC_REGISTRY.names()) - set(TOOL_PARAM_MODELS))
    if missing or extra:
        raise ValueError(f"tool spec coverage mismatch: missing={missing}, extra={extra}")
