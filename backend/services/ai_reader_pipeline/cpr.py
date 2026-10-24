"""Lossless v1-to-v2 Reader adapter; extraction is never required for migration.

The v2 additions describe only facts the original envelope actually contains.
An extraction window establishes page provenance, not field-level quote proof.
"""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from .policy import database_field_map_for_category


CONTRACT_VERSION = "2"


def _digest(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


@lru_cache(maxsize=8)
def _registry_fields(category: str) -> dict[str, Any]:
    registry = json.loads((Path(__file__).resolve().parents[2] / "config" /
                           "schema_registry.json").read_text(encoding="utf-8"))
    return {**registry.get("base_fields", {}),
            **registry.get("specific_fields", {}).get(category, {})}


def _without_windows(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _without_windows(item) for key, item in value.items()
                if key != "source_window"}
    if isinstance(value, list):
        return [_without_windows(item) for item in value]
    return value


def merge_extracted_context(result: Mapping[str, Any], batches: list[dict[str, Any]]) -> dict[str, Any]:
    """Bind same-pass contextual facts to curated variants, retaining provenance.

    Local model labels never become persistent identities. Conflicting or
    unbound facts remain explicit unresolved items, not silently guessed links.
    Curated outcome values must agree before a rich measurement replaces its
    conservative legacy adapter counterpart.
    """
    output = deepcopy(dict(result))
    document_id = str(output.get("document_id") or "")
    variants = {}
    for variant in output.get("evidence_variants", []):
        for context in [variant, *variant.get("source_contexts", [])]:
            if context.get("candidate_id"):
                variants[str(context["candidate_id"])] = variant
    sources = {item["source_id"]: item for item in output["source_locators"]}
    collections = {key: {} for key in ("experiments", "arms", "author_claims", "measurements")}
    replaced_fields = set()

    def unresolved(reason, item):
        entry = {"reason": reason, "content": deepcopy(item)}
        if entry not in output["unresolved_items"]:
            output["unresolved_items"].append(entry)

    for batch in batches:
        context = batch.get("cpr") or {}
        text = str(batch.get("window_text") or "")
        pages = batch.get("source_pages") or []
        source_map = {}
        document_source_id = None
        if context.get("_document_only") is True:
            locator = {"source_type": "paper", "document_id": document_id,
                "submission_id": output.get("submission_id"), "table_name": None, "row_id": None,
                "page": None, "section": None, "figure_or_table": None, "quote": "",
                "char_start": None, "char_end": None, "precision": "unresolved", "locator_status": "missing"}
            document_source_id = "source:paper:" + _digest(locator)
            sources[document_source_id] = {"source_id": document_source_id, **locator}
        for raw in context.get("source_locators", []):
            label = str(raw.get("source_id") or "")
            if not label or label in source_map:
                unresolved("missing_or_duplicate_local_source_id", raw)
                continue
            quote = str(raw.get("quote") or "")
            exact = bool(quote) and quote in text
            normalized = bool(quote) and " ".join(quote.split()) in " ".join(text.split())
            # A multi-page window does not prove which page contains a quote.
            page = pages[0] if len(pages) == 1 and isinstance(pages[0], int) else None
            locator = {"source_type": "paper", "document_id": document_id,
                       "submission_id": output.get("submission_id"), "table_name": None,
                       "row_id": None, "page": page, "section": raw.get("section"),
                       "figure_or_table": raw.get("figure_or_table"), "quote": quote,
                       "char_start": None, "char_end": None,
                       "precision": "quote" if quote else "page" if page else "unresolved",
                       "locator_status": "verified" if exact or normalized else "unverified" if quote or page else "missing"}
            source_id = "source:paper:" + _digest(locator)
            sources[source_id] = {"source_id": source_id, **locator}
            source_map[label] = source_id

        def bind_sources(raw):
            if document_source_id:
                return [document_source_id]
            labels = raw.get("source_ids") or []
            if not isinstance(labels, list) or not labels or any(str(label) not in source_map for label in labels):
                unresolved("missing_or_unknown_source_reference", raw)
                return None
            ids = sorted({source_map[str(label)] for label in labels})
            if not all(sources[sid]["locator_status"] == "verified" for sid in ids):
                unresolved("unverified_context_source", raw)
                return None
            return ids

        local = {}
        for key, id_key in (("experiments", "experiment_id"), ("arms", "arm_id")):
            local[key] = {}
            for raw in context.get(key, []):
                label = str(raw.get(id_key) or "")
                source_ids = bind_sources(raw)
                if not label or label in local[key] or source_ids is None:
                    unresolved("invalid_context_identity", raw)
                    continue
                item = {name: deepcopy(raw[name]) for name in ("description", "role", "experiment_id")
                        if name in raw and name != id_key}
                if key == "arms":
                    experiment_id = local["experiments"].get(str(item.get("experiment_id") or ""))
                    if not experiment_id or item.get("role") not in {"treatment", "control"}:
                        unresolved("invalid_arm_experiment_or_role", raw)
                        continue
                    item["experiment_id"] = experiment_id
                identity = {"document_id": document_id, **item,
                            "quotes": sorted({" ".join(sources[sid]["quote"].split()) for sid in source_ids})}
                identity_id = id_key.removesuffix("_id") + ":" + _digest(identity)
                local[key][label] = identity_id
                source_ids = sorted(set(source_ids + collections[key].get(identity_id, {}).get("source_ids", [])))
                collections[key][identity_id] = {**collections[key].get(identity_id, {}),
                                                 id_key: identity_id, **item, "source_ids": source_ids}
        for raw in context.get("arms", []):
            arm_id = local["arms"].get(str(raw.get("arm_id") or ""))
            if arm_id and raw.get("control_arm_id"):
                control_id = local["arms"].get(str(raw["control_arm_id"]))
                arm = collections["arms"][arm_id]
                control = collections["arms"].get(control_id, {})
                if control_id != arm_id and control.get("role") == "control" and control.get("experiment_id") == arm["experiment_id"]:
                    if arm.get("control_arm_id") not in (None, control_id):
                        unresolved("conflicting_control_arm_reference", raw)
                    else:
                        arm["control_arm_id"] = control_id
                else:
                    unresolved("invalid_control_arm_reference", raw)
        publication = context.get("publication") or {}
        if publication:
            source_ids = bind_sources(publication)
            if source_ids is not None:
                for key, value in publication.items():
                    if key not in {"title", "doi", "authors", "year", "journal", "source_ids"}:
                        continue
                    if key == "source_ids":
                        output["publication"][key] = sorted(set(output["publication"].get(key, []) + source_ids))
                    elif key not in output["publication"] or output["publication"][key] in (None, "", []):
                        output["publication"][key] = deepcopy(value)
                    elif output["publication"][key] != value and value not in (None, "", []):
                        unresolved("conflicting_publication_field", {key: value, "source_ids": source_ids})
        for raw in context.get("author_claims", []):
            source_ids = bind_sources(raw)
            if source_ids is None:
                continue
            if raw.get("kind") not in {"interpretation", "limitation", "direction", "comparison"} or not isinstance(raw.get("text"), str):
                unresolved("invalid_author_claim", raw)
                continue
            item = {"kind": raw["kind"], "text": raw["text"], "source_ids": source_ids}
            identity = _digest({"document_id": document_id, "kind": item["kind"], "text": item["text"]})
            item["source_ids"] = sorted(set(source_ids + collections["author_claims"].get(identity, {}).get("source_ids", [])))
            collections["author_claims"][identity] = item
        for raw in context.get("measurements", []):
            source_ids = bind_sources(raw)
            if source_ids is None:
                continue
            candidate_id = str(raw.get("candidate_id") or "")
            if candidate_id.isdigit():
                candidate_id = f"w{batch['window_index']:03d}-r{int(candidate_id):03d}"
            allowed = {str(candidate.get("candidate_id")) for candidate in batch.get("candidates", [])}
            variant = variants.get(candidate_id) if candidate_id in allowed else None
            field = str(raw.get("logical_field") or "")
            metadata = _registry_fields(str(variant.get("category"))) if variant else {}
            if not variant or "effect" not in metadata.get(field, {}).get("roles", []):
                unresolved("unbound_measurement_or_unknown_outcome", raw)
                continue
            column = database_field_map_for_category(variant["category"]).get(field, field)
            value = variant["record"].get(column, variant["record"].get(field))
            if value in (None, "") or ("value" in raw and raw["value"] != value):
                unresolved("measurement_disagrees_with_curated_record", raw)
                continue
            item = {"document_id": document_id, "submission_id": output.get("submission_id"),
                    "evidence_variant_id": variant["evidence_variant_id"], "logical_field": field,
                    "value": value, "source_ids": source_ids, "usable": True,
                    "validation_status": variant.get("validation_status", "needs_review"),
                    "review_flags": list(variant.get("review_flags") or [])}
            for name in ("unit", "timepoint"):
                if raw.get(name) is not None:
                    item[name] = deepcopy(raw[name])
            if raw.get("arm_id"):
                arm_id = local["arms"].get(str(raw["arm_id"]))
                if not arm_id:
                    unresolved("unknown_measurement_arm", raw)
                    continue
                if collections["arms"][arm_id].get("role") != "treatment":
                    unresolved("control_measurement_cannot_own_target_variant", raw)
                    continue
                item["arm_id"] = arm_id
            elif raw.get("experiment_id"):
                experiment_id = local["experiments"].get(str(raw["experiment_id"]))
                if not experiment_id:
                    unresolved("unknown_measurement_experiment", raw)
                    continue
                item["experiment_id"] = experiment_id
            if any("owner_mismatch" in str(flag) for flag in item["review_flags"]):
                item["usable"] = False
            measurement_id = "measurement:" + _digest({key: value for key, value in item.items()
                                                       if key not in {"source_ids", "validation_status", "review_flags"}})
            item["source_ids"] = sorted(set(source_ids + collections["measurements"].get(measurement_id, {}).get("source_ids", [])))
            collections["measurements"][measurement_id] = {"measurement_id": measurement_id, **item}
            replaced_fields.add((item["evidence_variant_id"], field))
        for item in context.get("unresolved_items", []):
            unresolved("extraction_unresolved", item)
    output["measurements"] = [item for item in output["measurements"]
                              if not ((item["evidence_variant_id"], item["logical_field"]) in replaced_fields
                                      and "field_source_precision_limited" in item.get("review_flags", []))]
    for key, items in collections.items():
        id_key = {"experiments": "experiment_id", "arms": "arm_id", "measurements": "measurement_id"}.get(key)
        existing = {str(item[id_key]) if id_key else _digest({name: value for name, value in item.items() if name != "source_ids"}): item
                    for item in output[key]}
        for index in sorted(items):
            item = items[index]
            identity = str(item[id_key]) if id_key else _digest({name: value for name, value in item.items() if name != "source_ids"})
            previous = existing.get(identity)
            if previous:
                item["source_ids"] = sorted(set(item.get("source_ids", []) + previous.get("source_ids", [])))
            existing[identity] = item
        output[key] = [existing[index] for index in sorted(existing)]
    output["source_locators"] = sorted(sources.values(), key=lambda item: item["source_id"])
    metadata = output["publication"]
    fields = ("title", "authors", "year", "journal")
    metadata["parsing_status"] = ("parsed" if all(metadata.get(key) for key in fields)
                                   else "partial" if any(metadata.get(key) for key in (*fields, "doi"))
                                   else "unavailable")
    return output


def migrate_to_cpr_v2(result: Mapping[str, Any], *, submission_id: Any = None) -> dict[str, Any]:
    """Copy an internal Reader envelope and add conservative, stable CPR facts.

    Legacy entries, variants and table projections remain usable as supplied.
    Calling again produces identical values and never mutates the input.
    Submission scope is optional while Reader runs, and supplied on publication.
    """
    output = _without_windows(deepcopy(dict(result)))
    if output.get("schema_version") != "ai-reader-entry-evidence":
        raise ValueError("CPR migration requires ai-reader-entry-evidence schema")
    version = str(output.get("contract_version") or "1")
    if version not in {"1", CONTRACT_VERSION}:
        raise ValueError(f"Unsupported Reader contract version: {version}")
    scope = submission_id if submission_id is not None else output.get("submission_id")
    previous_scope = output.get("submission_id")
    output["contract_version"] = CONTRACT_VERSION
    if scope is not None:
        output["submission_id"] = scope
    for key, default in (("experiments", []), ("arms", []), ("publication", {}),
                         ("author_claims", []), ("unresolved_items", [])):
        output.setdefault(key, default)
    if version == CONTRACT_VERSION:
        output.setdefault("source_locators", [])
        output.setdefault("measurements", [])
        if previous_scope != scope:
            # V2 callers may supply richer facts than v1 can derive. Re-scope
            # those facts and all their references instead of re-extracting them.
            replacements: dict[str, str] = {}
            for locator in output["source_locators"]:
                old_id = str(locator.get("source_id") or "")
                locator["submission_id"] = scope
                payload = {key: value for key, value in locator.items() if key != "source_id"}
                new_id = "source:" + str(locator.get("source_type") or "paper") + ":" + _digest(payload)
                locator["source_id"] = new_id
                if old_id:
                    replacements[old_id] = new_id

            def remap(value: Any) -> Any:
                if isinstance(value, dict):
                    return {key: remap(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [remap(item) for item in value]
                return replacements.get(value, value) if isinstance(value, str) else value

            output = remap(output)
            for measurement in output["measurements"]:
                old_payload = {key: measurement.get(key) for key in
                               ("document_id", "submission_id", "evidence_variant_id", "logical_field", "value")}
                generated_id = "measurement:" + _digest(old_payload)
                measurement["submission_id"] = scope
                old_id = str(measurement.get("measurement_id") or "")
                payload = ({**old_payload, "submission_id": scope} if old_id == generated_id else
                           {key: value for key, value in measurement.items() if key != "measurement_id"})
                new_id = "measurement:" + _digest(payload)
                measurement["measurement_id"] = new_id
                if old_id:
                    replacements[old_id] = new_id
            output = remap(output)
            output["source_locators"].sort(key=lambda item: item["source_id"])
        return output
    document_id = str(output.get("document_id") or "")
    sources: dict[str, dict[str, Any]] = {}
    measurements: list[dict[str, Any]] = []
    unresolved = output["unresolved_items"]
    for variant in output.get("evidence_variants", []):
        variant_id = str(variant.get("evidence_variant_id") or "")
        category = str(variant.get("category") or "uncertain")
        field_map = database_field_map_for_category(category)
        metadata = _registry_fields(category)
        record = variant.get("record") or {}
        contexts = variant.get("source_contexts") or [{
            "source_pages": variant.get("source_pages") or [],
            "owner_binding": variant.get("owner_binding") or {},
        }]
        field_sources: dict[str, list[str]] = {}

        def add_source(field: str, page: Any, *, quote: str = "", quote_status: str = "") -> None:
            valid_page = isinstance(page, int) and not isinstance(page, bool) and page > 0
            verified_quote = bool(quote) and quote_status in {"exact_match", "normalized_match"}
            locator = {
                "source_type": "paper", "document_id": document_id,
                "submission_id": scope, "table_name": None, "row_id": None,
                "evidence_variant_id": variant_id, "logical_field": field,
                "page": page if valid_page else None, "section": None,
                "figure_or_table": None, "quote": quote,
                "char_start": None, "char_end": None,
                "precision": "quote" if quote else "page" if valid_page else "unresolved",
                "locator_status": "verified" if verified_quote else "unverified" if (valid_page or quote) else "missing",
            }
            source_id = "source:paper:" + _digest(locator)
            sources[source_id] = {"source_id": source_id, **locator}
            if source_id not in field_sources.setdefault(field, []):
                field_sources[field].append(source_id)

        values = {field: record.get(column, record.get(field))
                  for field, column in field_map.items() if field in metadata
                  and record.get(column, record.get(field)) not in (None, "")}
        for context in contexts:
            pages = context.get("source_pages") or [None]
            for field in values:
                for page in pages:
                    # An owner quote is evidence for binding, not every cell.
                    add_source(field, page)
            owner = context.get("owner_binding") or {}
            quote = str(owner.get("source_quote") or "")
            if quote:
                # Quote validation occurred against the whole window, so do not
                # claim it belongs to each individual page in a multi-page window.
                add_source("owner_binding", pages[0] if len(pages) == 1 else None,
                           quote=quote, quote_status=str(owner.get("quote_status") or ""))
        mismatch = any(
            decision.get("reason") in {"explicit_result_owner_mismatch", "unverified_result_owner_mismatch"}
            for decision in variant.get("gate_decisions", [])
        ) or any(flag in {"outcome_fields_blocked_owner_mismatch", "unverified_result_owner_mismatch"}
                 for flag in variant.get("review_flags", []))
        for field, value in values.items():
            if "effect" not in metadata[field].get("roles", []):
                continue
            flags = list(variant.get("review_flags") or [])
            if "field_source_precision_limited" not in flags:
                flags.append("field_source_precision_limited")
            payload = {"document_id": document_id, "submission_id": scope,
                       "evidence_variant_id": variant_id, "logical_field": field, "value": value}
            measurements.append({"measurement_id": "measurement:" + _digest(payload), **payload,
                                 "usable": not mismatch, "validation_status": "needs_review",
                                 "review_flags": flags, "source_ids": field_sources.get(field, [])})
        if not variant.get("source_pages"):
            item = {"evidence_variant_id": variant_id, "reason": "field_source_precision_limited"}
            if item not in unresolved:
                unresolved.append(item)
    output["source_locators"] = sorted(sources.values(), key=lambda item: item["source_id"])
    output["measurements"] = measurements
    return output
