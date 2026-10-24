"""AI Reader entry, evidence-variant, and projection contract.

Entry identity is determined by the normalized target-gene set and an exact
RNA sequence when one is reported.  Treatment protocol fields never split or
merge entries; they remain attached to independent evidence variants.

The gate is deliberately asymmetric:

* deterministic structural contradictions are blocked;
* semantic uncertainty is retained with review flags;
* compatible redundancy is normalized and recorded as a diagnostic.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .field_validation import validate_field_value
from .policy import database_field_map_for_category


SCHEMA_VERSION = "ai-reader-entry-evidence"
PIPELINE_VERSION = "ai-reader-pipeline-cpr-v2"
CURATION_POLICY_VERSION = "ai-reader-policy"
SUPPORTED_CATEGORIES = frozenset({"sigs", "higs", "migs", "vigs", "others", "uncertain"})
TARGET_GENE_FIELD = "target_gene"
TARGET_GENE_COLUMN = "Target Gene"
RNA_SEQUENCE_FIELD = "rna_sequence"
RNA_SEQUENCE_COLUMN = "RNA Pesticide sequence"
TARGET_GENE_PLACEHOLDERS = frozenset(
    {"n/a", "na", "unknown", "not reported", "not available", "not applicable", "none"}
)
_GENE_SPLIT = re.compile(r"\s*(?:\+|;|,|\band\b)\s*", re.IGNORECASE)
_SEQUENCE_CHARS = re.compile(r"^[ACGTUNacgtun\s\-]+$")
_RELATIVE_FRACTION = re.compile(r"(?<![\d.])(0?\.\d+|1(?:\.0+)?)(?![\d.])")
_REDUCTION_PERCENT = re.compile(
    r"(?:reduced|decreased)\s+by\s+(\d+(?:\.\d+)?)\s*%|"
    r"(\d+(?:\.\d+)?)\s*%\s*(?:reduction|decrease)",
    re.IGNORECASE,
)
_SOFT_FIELD_REASONS = frozenset(
    {
        "invalid_enum",
        "unsupported_rna_type",
        "unrecognized_stage_expression",
        "schema_missing_enum_set",
    }
)
_DIAGNOSTIC_FIELD_REASONS = frozenset({"field_suspended", "not_applicable"})


@dataclass(frozen=True)
class ContractResult:
    entries: list[dict[str, Any]]
    evidence_variants: list[dict[str, Any]]
    projections: list[dict[str, Any]]
    field_rejections: list[dict[str, Any]]
    gate_decisions: list[dict[str, Any]]
    variant_rejections: list[dict[str, Any]]


def _stable_id(prefix: str, payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        dict(payload),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}_{digest}"


def _category(record: Mapping[str, Any], default_category: str) -> str:
    value = str(
        record.get("category")
        or record.get("Category")
        or default_category
        or "uncertain"
    ).strip().casefold()
    return value if value in SUPPORTED_CATEGORIES else "uncertain"


def _field_metadata(
    field_registry: Mapping[str, Any],
    category: str,
) -> dict[str, Mapping[str, Any]]:
    metadata: dict[str, Mapping[str, Any]] = {}
    base_fields = field_registry.get("base_fields")
    if isinstance(base_fields, Mapping):
        metadata.update(
            (str(key), value)
            for key, value in base_fields.items()
            if isinstance(value, Mapping)
        )
    specific_fields = field_registry.get("specific_fields")
    if isinstance(specific_fields, Mapping):
        category_fields = specific_fields.get(category)
        if isinstance(category_fields, Mapping):
            metadata.update(
                (str(key), value)
                for key, value in category_fields.items()
                if isinstance(value, Mapping)
            )
    return metadata


def _clean_record(
    record: Mapping[str, Any],
    *,
    default_category: str,
    field_registry: Mapping[str, Any],
    record_index: int,
) -> tuple[str, dict[str, str], dict[str, str], list[dict[str, Any]]]:
    category = _category(record, default_category)
    field_map = database_field_map_for_category(category)
    metadata = _field_metadata(field_registry, category)
    cleaned: dict[str, str] = {}
    logical_values: dict[str, str] = {}
    rejections: list[dict[str, Any]] = []
    reserved = {"category", "Category", "owner_binding"}
    known_keys = reserved | set(field_map) | set(field_map.values())
    for input_field, raw_value in record.items():
        if input_field in known_keys or raw_value in (None, ""):
            continue
        rejections.append(
            {
                "record_index": record_index,
                "field": str(input_field),
                "raw_value": raw_value,
                "reason": "unsupported_field",
                "action": "dropped",
                "gate_level": "hard",
            }
        )
    for logical_field, physical_column in field_map.items():
        logical_raw = record.get(logical_field)
        physical_raw = record.get(physical_column)
        if (
            logical_raw not in (None, "")
            and physical_raw not in (None, "")
            and logical_raw != physical_raw
        ):
            rejections.append(
                {
                    "record_index": record_index,
                    "field": physical_column,
                    "raw_value": physical_raw,
                    "reason": "conflicting_physical_alias",
                    "action": "dropped",
                    "gate_level": "hard",
                }
            )
        raw_value = logical_raw if logical_raw not in (None, "") else physical_raw
        if raw_value in (None, ""):
            continue
        if isinstance(raw_value, (Mapping, Sequence)) and not isinstance(raw_value, str):
            rejections.append(
                {
                    "record_index": record_index,
                    "field": physical_column,
                    "raw_value": raw_value,
                    "reason": "invalid_field_type",
                    "action": "dropped",
                    "gate_level": "hard",
                }
            )
            continue
        value = str(raw_value).strip()
        field_metadata = metadata.get(logical_field)
        if not value:
            continue
        if not isinstance(field_metadata, Mapping):
            rejections.append(
                {
                    "record_index": record_index,
                    "field": physical_column,
                    "raw_value": raw_value,
                    "reason": "registry_missing",
                    "action": "dropped",
                    "gate_level": "hard",
                }
            )
            continue
        validation = validate_field_value(value, field_metadata)
        if validation.value:
            cleaned[physical_column] = validation.value
            logical_values[logical_field] = validation.value
        else:
            gate_level = (
                "soft"
                if validation.reason in _SOFT_FIELD_REASONS
                else "allow"
                if validation.reason in _DIAGNOSTIC_FIELD_REASONS
                else "hard"
            )
            rejections.append(
                {
                    "record_index": record_index,
                    "field": physical_column,
                    "raw_value": raw_value,
                    "reason": validation.reason,
                    "action": "dropped",
                    "gate_level": gate_level,
                }
            )
    cleaned["Category"] = category
    return category, cleaned, logical_values, rejections


def _gene_parts(value: Any) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        raw_parts = [str(item).strip() for item in value]
    else:
        raw_parts = _GENE_SPLIT.split(str(value or "").strip())
    display_by_key: dict[str, str] = {}
    for part in raw_parts:
        display = " ".join(part.split())
        key = display.casefold()
        if display and key not in TARGET_GENE_PLACEHOLDERS:
            display_by_key.setdefault(key, display)
    keys = tuple(sorted(display_by_key))
    display = tuple(display_by_key[key] for key in keys)
    return keys, display


def _sequence_identity(value: Any) -> tuple[str, str]:
    raw = str(value or "").strip()
    if not raw or raw.casefold() in TARGET_GENE_PLACEHOLDERS:
        return "", "not_reported"
    if not _SEQUENCE_CHARS.fullmatch(raw):
        return "", "ambiguous"
    normalized = re.sub(r"[\s\-]+", "", raw).upper().replace("U", "T")
    if not normalized:
        return "", "not_reported"
    return normalized, "reported_exact"


def _normalized_quote_text(value: str) -> str:
    normalized = value.casefold().replace("\u00ad", "").replace("-", "")
    return " ".join(normalized.split())


def _quote_status(quote: str, source_window: str) -> str:
    if not quote:
        return "missing"
    if quote in source_window:
        return "exact_match"
    if (
        source_window
        and _normalized_quote_text(quote)
        in _normalized_quote_text(source_window)
    ):
        return "normalized_match"
    return "unverified"


def _outcome_fields(
    logical_values: Mapping[str, str],
    metadata: Mapping[str, Mapping[str, Any]],
) -> set[str]:
    outcome: set[str] = set()
    for logical_field in logical_values:
        roles = metadata.get(logical_field, {}).get("roles") or ()
        if isinstance(roles, Sequence) and not isinstance(roles, (str, bytes)):
            if "effect" in roles:
                outcome.add(logical_field)
    return outcome


def _relative_reduction_conflict(value: str) -> bool:
    fraction_match = _RELATIVE_FRACTION.search(value)
    reduction_match = _REDUCTION_PERCENT.search(value)
    if not fraction_match or not reduction_match:
        return False
    fraction = float(fraction_match.group(1))
    reduction = float(reduction_match.group(1) or reduction_match.group(2))
    expected_reduction = (1.0 - fraction) * 100.0
    return abs(expected_reduction - reduction) > 1.0


def _decision(
    *,
    record_index: int,
    level: str,
    reason: str,
    action: str,
    fields: Sequence[str] = (),
) -> dict[str, Any]:
    return {
        "record_index": record_index,
        "level": level,
        "reason": reason,
        "action": action,
        "fields": list(fields),
    }


def build_contract(
    records: Sequence[Mapping[str, Any]],
    *,
    default_category: str = "",
    field_registry: Mapping[str, Any] | None = None,
    candidate_contexts: Sequence[Mapping[str, Any]] | None = None,
) -> ContractResult:
    """Build the contract without cross-record field propagation."""
    if not isinstance(field_registry, Mapping):
        raise ValueError("field_registry is required for projection")

    contexts = list(candidate_contexts or ())
    entries_by_id: dict[str, dict[str, Any]] = {}
    variants_by_id: dict[str, dict[str, Any]] = {}
    projections_by_id: dict[str, dict[str, Any]] = {}
    field_rejections: list[dict[str, Any]] = []
    gate_decisions: list[dict[str, Any]] = []
    variant_rejections: list[dict[str, Any]] = []

    for record_index, raw_record in enumerate(records):
        context = contexts[record_index] if record_index < len(contexts) else {}
        if not isinstance(raw_record, Mapping):
            variant_rejections.append(
                {
                    "record_index": record_index,
                    "candidate_id": str(context.get("candidate_id") or ""),
                    "source_pages": list(context.get("source_pages") or []),
                    "reason": "invalid_record_type",
                    "action": "quarantined",
                    "gate_level": "hard",
                }
            )
            continue
        category, cleaned, logical_values, rejections = _clean_record(
            raw_record,
            default_category=default_category,
            field_registry=field_registry,
            record_index=record_index,
        )
        field_rejections.extend(rejections)
        gene_keys, gene_display = _gene_parts(logical_values.get(TARGET_GENE_FIELD))
        if not gene_keys:
            variant_rejections.append(
                {
                    "record_index": record_index,
                    "candidate_id": str(context.get("candidate_id") or ""),
                    "source_pages": list(context.get("source_pages") or []),
                    "category": category,
                    "field": TARGET_GENE_COLUMN,
                    "reason": "entry_identity_missing_target_gene",
                    "action": "quarantined",
                    "gate_level": "hard",
                    "record": cleaned,
                }
            )
            continue
        cleaned[TARGET_GENE_COLUMN] = " + ".join(gene_display)
        logical_values[TARGET_GENE_FIELD] = cleaned[TARGET_GENE_COLUMN]

        review_flags: list[str] = []
        unprojected_fields: list[dict[str, Any]] = []
        for rejection in rejections:
            gate_level = str(rejection.get("gate_level") or "hard")
            if gate_level not in {"soft", "allow"}:
                continue
            unprojected_fields.append(
                {
                    "field": str(rejection.get("field") or ""),
                    "raw_value": rejection.get("raw_value"),
                    "reason": str(rejection.get("reason") or ""),
                    "gate_level": gate_level,
                }
            )
            if gate_level == "soft":
                flag = "field_review:" + str(rejection.get("reason") or "unknown")
                if flag not in review_flags:
                    review_flags.append(flag)
                gate_decisions.append(
                    _decision(
                        record_index=record_index,
                        level="soft",
                        reason=str(rejection.get("reason") or "field_review"),
                        action="omit_public_field_and_retain_raw_for_review",
                        fields=[str(rejection.get("field") or "")],
                    )
                )

        sequence, sequence_status = _sequence_identity(
            logical_values.get(RNA_SEQUENCE_FIELD)
        )
        if sequence_status != "reported_exact":
            review_flags.append(f"sequence_{sequence_status}")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason=f"sequence_{sequence_status}",
                    action="retain_for_review",
                )
            )

        metadata = _field_metadata(field_registry, category)
        outcome_logical_fields = _outcome_fields(logical_values, metadata)
        relative_value = logical_values.get("relative_mrna_level", "")
        if relative_value and _relative_reduction_conflict(relative_value):
            relative_column = str(
                metadata.get("relative_mrna_level", {}).get("db_column")
                or "Relative mRNA Level"
            )
            cleaned.pop(relative_column, None)
            logical_values.pop("relative_mrna_level", None)
            outcome_logical_fields.discard("relative_mrna_level")
            review_flags.append("relative_level_reduction_arithmetic_conflict")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="hard",
                    reason="relative_level_reduction_arithmetic_conflict",
                    action="drop_contradictory_outcome_field",
                    fields=[relative_column],
                )
            )
        owner_binding = raw_record.get("owner_binding")
        owner_keys: tuple[str, ...] = ()
        owner_display: tuple[str, ...] = ()
        measured_keys: tuple[str, ...] = ()
        measured_display: tuple[str, ...] = ()
        owner_quote = ""
        if isinstance(owner_binding, Mapping):
            owner_keys, owner_display = _gene_parts(
                owner_binding.get("target_genes")
                or owner_binding.get("target_gene")
                or owner_binding.get("result_owner")
            )
            measured_keys, measured_display = _gene_parts(
                owner_binding.get("measured_genes")
            )
            owner_quote = str(owner_binding.get("source_quote") or "").strip()
        elif owner_binding not in (None, ""):
            review_flags.append("owner_binding_malformed")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason="owner_binding_malformed",
                    action="ignore_binding_and_retain",
                )
            )

        owner_quote_status = _quote_status(
            owner_quote,
            str(context.get("source_window") or ""),
        )
        owner_mismatch = bool(owner_keys and owner_keys != gene_keys)
        grounded_owner_mismatch = (
            owner_mismatch
            and owner_quote_status in {"exact_match", "normalized_match"}
        )
        if outcome_logical_fields and grounded_owner_mismatch:
            blocked_columns = [
                str(metadata[field].get("db_column") or field)
                for field in sorted(outcome_logical_fields)
            ]
            for field in blocked_columns:
                cleaned.pop(field, None)
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="hard",
                    reason="explicit_result_owner_mismatch",
                    action="drop_contradictory_outcome_fields",
                    fields=blocked_columns,
                )
            )
            review_flags.append("outcome_fields_blocked_owner_mismatch")
        elif outcome_logical_fields and owner_mismatch:
            review_flags.append("unverified_result_owner_mismatch")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason="unverified_result_owner_mismatch",
                    action="retain_for_review",
                    fields=[
                        str(metadata[field].get("db_column") or field)
                        for field in sorted(outcome_logical_fields)
                    ],
                )
            )
        elif outcome_logical_fields and not owner_keys:
            review_flags.append("owner_binding_missing")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason="owner_binding_missing",
                    action="retain_for_review",
                    fields=[
                        str(metadata[field].get("db_column") or field)
                        for field in sorted(outcome_logical_fields)
                    ],
                )
            )
        elif owner_keys == gene_keys and owner_binding:
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="allow",
                    reason="owner_binding_exact_or_normalized_match",
                    action="retain",
                )
            )
        if owner_keys and owner_quote_status == "missing":
            review_flags.append("owner_quote_missing")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason="owner_quote_missing",
                    action="retain_for_review",
                )
            )
        elif (
            owner_keys
            and owner_quote_status == "unverified"
            and not owner_mismatch
        ):
            review_flags.append("owner_quote_unverified")
            gate_decisions.append(
                _decision(
                    record_index=record_index,
                    level="soft",
                    reason="owner_quote_unverified",
                    action="retain_for_review",
                )
            )

        identity_payload: dict[str, Any] = {
            "target_genes": list(gene_keys),
            "rna_sequence": sequence,
        }
        if sequence_status != "reported_exact":
            identity_payload["provisional_variant"] = _stable_id(
                "identity-source",
                {"record": cleaned},
            )
        entry_id = _stable_id("entry", identity_payload)
        validation_status = "needs_review" if review_flags else "validated"
        entry = entries_by_id.setdefault(
            entry_id,
            {
                "entry_id": entry_id,
                "target_genes": list(gene_display),
                "rna_sequence": sequence,
                "sequence_status": sequence_status,
                "categories": [],
                "validation_status": validation_status,
                "review_flags": [],
            },
        )
        if category not in entry["categories"]:
            entry["categories"].append(category)
        for flag in review_flags:
            if flag not in entry["review_flags"]:
                entry["review_flags"].append(flag)
        if entry["review_flags"]:
            entry["validation_status"] = "needs_review"

        normalized_owner_binding = {
            "target_genes": list(owner_display),
            "measured_genes": list(measured_display),
            "source_quote": owner_quote,
            "quote_status": owner_quote_status,
        }
        variant_payload = {
            "entry_id": entry_id,
            "record": cleaned,
            "owner_target_genes": list(owner_keys),
            "measured_genes": list(measured_keys),
        }
        evidence_variant_id = _stable_id("variant", variant_payload)
        variant_gate_decisions = [
            {
                key: value
                for key, value in item.items()
                if key != "record_index"
            }
            for item in gate_decisions
            if item.get("record_index") == record_index
        ]
        variant = {
            "evidence_variant_id": evidence_variant_id,
            "entry_id": entry_id,
            "candidate_id": str(context.get("candidate_id") or ""),
            "category": category,
            "record": cleaned,
            "source_pages": list(context.get("source_pages") or []),
            "owner_binding": normalized_owner_binding,
            "validation_status": validation_status,
            "review_flags": review_flags,
            "unprojected_fields": unprojected_fields,
            "gate_decisions": variant_gate_decisions,
            "source_contexts": [{
                "candidate_id": str(context.get("candidate_id") or ""),
                "source_pages": list(context.get("source_pages") or []),
                "owner_binding": normalized_owner_binding,
            }],
        }
        existing_variant = variants_by_id.get(evidence_variant_id)
        if existing_variant is None:
            variants_by_id[evidence_variant_id] = variant
        else:
            # Variant identity deliberately excludes extraction-window identity.
            # Repeated findings must accumulate their independent provenance.
            for key in ("source_pages", "source_contexts", "review_flags", "gate_decisions", "unprojected_fields"):
                for item in variant[key]:
                    if item not in existing_variant[key]:
                        existing_variant[key].append(item)
            if existing_variant["review_flags"]:
                existing_variant["validation_status"] = "needs_review"
        projection_id = _stable_id(
            "projection",
            {"entry_id": entry_id, "evidence_variant_id": evidence_variant_id},
        )
        projections_by_id.setdefault(
            projection_id,
            {
                "projection_id": projection_id,
                "entry_id": entry_id,
                "evidence_variant_id": evidence_variant_id,
                "category": category,
                "validation_status": validation_status,
                "review_flags": review_flags,
                "record": cleaned,
            },
        )

    # A later duplicate may add review flags to the retained variant. Keep its
    # public table projection's quality status synchronized with that variant.
    for projection in projections_by_id.values():
        retained = variants_by_id[projection["evidence_variant_id"]]
        projection["validation_status"] = retained["validation_status"]
        projection["review_flags"] = list(retained["review_flags"])

    return ContractResult(
        entries=list(entries_by_id.values()),
        evidence_variants=list(variants_by_id.values()),
        projections=list(projections_by_id.values()),
        field_rejections=field_rejections,
        gate_decisions=gate_decisions,
        variant_rejections=variant_rejections,
    )
