"""Validate a closed query vocabulary before any graph provider is consulted."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .contracts import EvidenceQueryIntent, EvidenceWorkspace


@dataclass(frozen=True)
class PathTemplate:
    template_id: str
    anchor_types: frozenset[str]
    target_types: frozenset[str]
    anchor_operators: frozenset[str] = frozenset({"all"})
    strategies: frozenset[str] = frozenset({"reseed", "step"})


PATH_TEMPLATE_REGISTRY = {
    item.template_id: item for item in (
        PathTemplate("entry_to_variants_v1", frozenset({"document", "paper_entry"}), frozenset({"evidence_variant"}), frozenset({"all", "any"})),
        PathTemplate("gene_to_variants_v1", frozenset({"gene", "paper_entry", "database_record"}), frozenset({"evidence_variant"}), frozenset({"all", "any"})),
        PathTemplate("variant_to_context_v1", frozenset({"evidence_variant", "database_record"}), frozenset({"condition", "outcome"})),
        PathTemplate("variant_to_sources_v1", frozenset({"evidence_variant", "outcome"}), frozenset({"source"})),
        PathTemplate("variant_to_records_v1", frozenset({"evidence_variant", "gene", "taxon"}), frozenset({"database_record"}), frozenset({"all", "any"})),
    )
}


@lru_cache(maxsize=1)
def logical_fields() -> frozenset[str]:
    registry = json.loads((Path(__file__).resolve().parents[2] / "config/schema_registry.json").read_text(encoding="utf-8"))
    return frozenset(registry["base_fields"]) | frozenset(
        field for fields in registry.get("specific_fields", {}).values() for field in fields)


class UnsupportedQuery(ValueError):
    pass


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def semantic_dedup_key(intent: EvidenceQueryIntent | dict) -> str:
    parsed = EvidenceQueryIntent.model_validate(intent)
    value = parsed.model_dump(mode="json", exclude={"intent_id", "run_id", "goal", "requested_by", "caused_by_ref", "issue_id", "resolution_agent"})
    value["anchor_refs"] = sorted({canonical_json(ref) for ref in value["anchor_refs"]})
    scopes = []
    for scope in value["scope"]:
        scope.pop("value_origin", None)
        if scope["value_match_mode"] == "canonical":
            literal = scope["value"]
            scope["value"] = ([item.casefold().strip() if isinstance(item, str) else item for item in literal]
                              if isinstance(literal, list) else literal.casefold().strip() if isinstance(literal, str) else literal)
        if scope["operator"] == "in" and isinstance(scope["value"], list):
            scope["value"] = sorted({canonical_json(item) for item in scope["value"]})
        scopes.append(canonical_json(scope))
    value["scope"] = sorted(set(scopes))
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class FixedQueryPlanner:
    def plan(self, intent: EvidenceQueryIntent | dict, *, workspace: EvidenceWorkspace | dict | None = None) -> EvidenceQueryIntent:
        parsed = EvidenceQueryIntent.model_validate(intent)
        template = PATH_TEMPLATE_REGISTRY.get(parsed.path_template_id)
        if template is None:
            raise UnsupportedQuery("path_template_id is not a registered template version")
        if any(ref.object_type not in template.anchor_types for ref in parsed.anchor_refs):
            raise UnsupportedQuery("anchor type is not allowed by template")
        if parsed.target_type not in template.target_types:
            raise UnsupportedQuery("target type is not allowed by template")
        if parsed.anchor_operator not in template.anchor_operators or parsed.strategy not in template.strategies:
            raise UnsupportedQuery("anchor operator or strategy is not allowed by template")
        for scope in parsed.scope:
            if scope.field_concept not in logical_fields():
                raise UnsupportedQuery("scope must reference a registered logical field concept")
            if scope.value_from_evidence is not None:
                raise UnsupportedQuery("scope evidence references must be resolved before graph execution")
            if scope.value is None or isinstance(scope.value, dict):
                raise UnsupportedQuery("scope requires a scalar or in-list literal value")
            if isinstance(scope.value, (list, tuple)) and any(isinstance(v, (dict, list, tuple)) or v is None for v in scope.value):
                raise UnsupportedQuery("scope values must be scalar literals")
            if scope.operator == "in" and not scope.value:
                raise UnsupportedQuery("in requires at least one literal value")
            if scope.operator in {"gt", "gte", "lt", "lte"}:
                if isinstance(scope.value, bool):
                    raise UnsupportedQuery("ordered scope comparisons require a number")
                try:
                    if not math.isfinite(float(scope.value)):
                        raise ValueError("non-finite")
                except (ValueError, TypeError):
                    raise UnsupportedQuery("ordered scope comparisons require a number") from None
        if workspace is not None:
            workspace = EvidenceWorkspace.model_validate(workspace)
            if workspace.run_id != parsed.run_id:
                raise UnsupportedQuery("workspace belongs to another run")
        if parsed.strategy == "step":
            if workspace is None:
                raise UnsupportedQuery("step requires an existing workspace")
            visible = set(workspace.subgraph.node_ids) | {r.object_id for r in workspace.current_anchor_refs}
            if not all(ref.object_id in visible for ref in parsed.anchor_refs):
                raise UnsupportedQuery("step anchors must already exist in the workspace")
        # Reject non-JSON/non-finite values before consulting the provider.
        semantic_dedup_key(parsed)
        return parsed
