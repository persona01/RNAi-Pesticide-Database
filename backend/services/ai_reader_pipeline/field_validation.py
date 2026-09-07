"""Fail-closed field validation for AI Reader database projections."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class FieldValidationResult:
    value: str = ""
    reason: str = ""


_ORDINALS = {
    "first": "1st",
    "second": "2nd",
    "third": "3rd",
    "fourth": "4th",
    "fifth": "5th",
    "sixth": "6th",
    "seventh": "7th",
    "eighth": "8th",
    "ninth": "9th",
    "tenth": "10th",
    "last": "last",
}
_ORDINAL_PATTERN = (
    r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|"
    r"ninth|tenth|last|(?:[1-9]|10)(?:st|nd|rd|th))"
)
_IMMATURE_PATTERN = re.compile(
    rf"\b(?:(?P<prefix>{_ORDINAL_PATTERN})\s+instar\s+)?"
    rf"(?:larva|larvae|larval|nymph|nymphs|nymphal)"
    rf"(?:\s*\((?P<suffix>{_ORDINAL_PATTERN})\s+instar\))?\b",
    re.IGNORECASE,
)


def _canonical_ordinal(value: str) -> str:
    folded = value.casefold()
    if folded in _ORDINALS:
        return _ORDINALS[folded]
    match = re.fullmatch(r"([1-9]|10)(?:st|nd|rd|th)", folded)
    return match.group(0) if match else ""


def _normalize_stage(value: str) -> FieldValidationResult:
    folded = value.casefold()
    stages: list[tuple[int, str]] = []
    if re.search(r"\beggs?\b", folded):
        stages.append((0, "Egg"))
    for match in _IMMATURE_PATTERN.finditer(value):
        ordinal = _canonical_ordinal(match.group("prefix") or match.group("suffix") or "")
        label = "Larva/Nymph"
        if ordinal:
            label += f" ({ordinal} instar)"
        stages.append((1, label))
    if re.search(r"\b(?:pupa|pupae|pupal)\b", folded):
        stages.append((2, "Pupa"))
    if re.search(r"\b(?:adult|adults|adult insect|adult insects)\b", folded):
        stages.append((3, "Adult"))
    if not stages:
        return FieldValidationResult(reason="unrecognized_stage_expression")
    unique = sorted(set(stages), key=lambda item: (item[0], item[1]))
    return FieldValidationResult(value="; ".join(label for _, label in unique))


def validate_field_value(
    value: str,
    metadata: Mapping[str, Any],
) -> FieldValidationResult:
    """Validate one non-empty source value according to its registry policy."""
    policy = metadata.get("ai_reader_validation")
    if isinstance(policy, Mapping):
        mode = policy.get("mode")
    else:
        roles = metadata.get("roles")
        has_enum_role = (
            isinstance(roles, Sequence)
            and not isinstance(roles, (str, bytes))
            and "enum" in roles
        )
        enums = metadata.get("enums")
        has_enum_set = isinstance(enums, Sequence) and not isinstance(enums, (str, bytes))
        mode = "closed_enum" if has_enum_role or has_enum_set else "source_text"
    if mode == "suspended":
        return FieldValidationResult(reason="field_suspended")
    if mode == "structured_stage":
        return _normalize_stage(value)
    if mode in {"closed_enum", "closed_enum_with_aliases"}:
        policy = policy if isinstance(policy, Mapping) else {}
        null_values = policy.get("null_values")
        if isinstance(null_values, Sequence) and not isinstance(null_values, (str, bytes)):
            if value.strip().casefold() in {
                str(item).strip().casefold() for item in null_values
            }:
                return FieldValidationResult(reason="not_applicable")
        enums = metadata.get("enums")
        if not isinstance(enums, Sequence) or isinstance(enums, (str, bytes)):
            return FieldValidationResult(reason="schema_missing_enum_set")
        canonical = {
            str(item).strip().casefold(): str(item).strip()
            for item in enums
            if str(item).strip()
        }
        if mode == "closed_enum_with_aliases":
            aliases = policy.get("value_aliases")
            if isinstance(aliases, Mapping):
                for alias, target in aliases.items():
                    canonical_target = canonical.get(str(target).strip().casefold())
                    if canonical_target:
                        canonical[str(alias).strip().casefold()] = canonical_target
        matched = canonical.get(value.strip().casefold())
        if matched:
            return FieldValidationResult(value=matched)
        reason = str(policy.get("invalid_reason") or "invalid_enum")
        return FieldValidationResult(reason=reason)
    return FieldValidationResult(value=value)
