from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


SlotPlacement = Literal["header", "filter", "compare_filter", "primary_field", "ref", "limit"]
FieldCardinality = Literal["one", "zero_or_more", "one_or_more", "exactly_two", "at_least_three"]
ValueCardinality = Literal["one", "many"]
FieldSource = Literal["explicit", "semantic_domain", "system_bound", "default"]


@dataclass(frozen=True)
class ArgumentSlotSpec:
    name: str
    placement: SlotPlacement
    required: bool = False
    defaulted: bool = False
    default_value: Any = None
    ref_position: Literal["none", "top_level", "filter_value"] = "none"


@dataclass(frozen=True)
class FieldSlotSpec:
    """One logical field binding owned by a tool contract."""

    name: str
    parameter_names: tuple[str, ...]
    cardinality: FieldCardinality
    allowed_roles: tuple[str, ...] = ()
    accepted_sources: tuple[FieldSource, ...] = (
        "explicit",
        "semantic_domain",
        "system_bound",
        "default",
    )
    domain_capability: str = "projection"
    semantic_target: bool = False


@dataclass(frozen=True)
class OutputSlotSpec:
    """A semantic tool output with an explicit value cardinality."""

    path: str
    cardinality: ValueCardinality


SLOT_LEGEND: dict[str, str] = {
    "h": "hdr",
    "f": "filter",
    "cf": "compare",
    "pf": "field",
    "r": "ref",
    "l": "limit",
    "!": "req",
    "?": "opt",
    "d": "d",
}

GLOBAL_SLOT_SPECS: tuple[ArgumentSlotSpec, ...] = (
    ArgumentSlotSpec(
        name="table_group",
        placement="header",
        defaulted=True,
        default_value="all_rnai_tables",
    ),
)


def compact_slot_code(spec: ArgumentSlotSpec) -> str:
    code = _PLACEMENT_CODES[spec.placement]
    code += "!" if spec.required and not spec.defaulted else "?"
    if spec.defaulted:
        code += "d"
    return code


def tool_argument_slots(spec) -> tuple[ArgumentSlotSpec, ...]:
    return tuple(
        slot
        for slot in (getattr(spec, "argument_slots", ()) or ())
        if slot.name != "table_group"
    )


def planner_tool_card(spec) -> dict[str, Any]:
    card: dict[str, Any] = {}
    capabilities = tuple(getattr(spec, "capabilities", ()) or ())
    blocked = tuple(getattr(spec, "blocked_capabilities", ()) or ())
    roles = tuple(dict.fromkeys(
        role
        for field_slot in (getattr(spec, "field_slots", ()) or ())
        for role in field_slot.allowed_roles
    ))
    if capabilities:
        card["c"] = capabilities
    if blocked:
        card["x"] = blocked
    if roles:
        card["r"] = roles
    slots = {
        slot.name: compact_slot_code(slot)
        for slot in tool_argument_slots(spec)
    }
    if slots:
        card["slots"] = slots
    output_slots = getattr(spec, "output_slots", None) or {}
    if output_slots:
        card["out"] = {
            name: output.cardinality
            for name, output in output_slots.items()
        }
    return card


def planner_global_slots() -> dict[str, str]:
    return {
        spec.name: compact_slot_code(spec)
        for spec in GLOBAL_SLOT_SPECS
    }


def slot_placement(name: str) -> SlotPlacement:
    if name == "scopes":
        return "compare_filter"
    if name in {"scope", "query", "value"}:
        return "filter"
    if name in {"field_concept", "field_concepts", "group_field_concept", "rank_field_concept", "effect_fields"}:
        return "primary_field"
    if name == "value_from":
        return "ref"
    if name.endswith("_limit") or name == "limit":
        return "limit"
    return "filter"


_PLACEMENT_CODES: dict[SlotPlacement, str] = {
    "header": "h",
    "filter": "f",
    "compare_filter": "cf",
    "primary_field": "pf",
    "ref": "r",
    "limit": "l",
}
