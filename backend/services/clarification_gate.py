"""Decide when a user response is required before a plan can be built."""

from __future__ import annotations

from dataclasses import dataclass, field

from .query_shape_resolver import Operation


@dataclass
class ClarificationDecision:
    required: bool = False
    reason_code: str | None = None
    slot: str | None = None
    question: str | None = None
    candidates: list[dict] = field(default_factory=list)


class ClarificationGate:
    """Expose clarification only for user-resolvable blocking ambiguity."""

    ENTITY_SCORE_THRESHOLD = 0.85
    ENTITY_SCORE_MARGIN = 0.05

    def evaluate(self, query: str, skeleton, hints: dict | None = None) -> ClarificationDecision:
        hints = hints or {}
        lowered = str(query or "").lower()
        operation = getattr(skeleton.operation, "value", skeleton.operation)
        if operation == Operation.CLARIFY.value and not self._has_resolved_context(skeleton, hints):
            return ClarificationDecision(
                required=True,
                reason_code="empty_or_unclear_request",
                slot="intent",
                question="Please provide more detail, for example a species, method, or gene.",
            )

        if any(term in lowered for term in ("compare", "contrast", "difference", "different", "vs", "versus")):
            return ClarificationDecision()

        semantic_ir = hints.get("semantic_ir")
        blocking_slots = list(getattr(semantic_ir, "blocking_slots", []) or []) if semantic_ir is not None else []
        if blocking_slots:
            return ClarificationDecision(
                required=True,
                reason_code="ambiguous_target_pest",
                slot=blocking_slots[0],
                question="Please specify which pest or species you mean.",
            )

        entity_hints = hints.get("entity_hints", {})
        if self._generic_target_query(lowered) and not entity_hints.get("resolved_entities"):
            if any(term in lowered for term in ("most records", "top genes", "rank ", "ranked", "compare ")):
                return ClarificationDecision()
            if not any(
                term in lowered
                for term in (
                    "show",
                    "list",
                    "find",
                    "records",
                    "record",
                    "data",
                    "pull up",
                    "search",
                    "report",
                    "papers",
                    "studies",
                )
            ):
                return ClarificationDecision()
            return ClarificationDecision(
                required=True,
                reason_code="ambiguous_target_pest",
                slot="Target Pest",
                question="Please specify which pest or species you mean.",
            )

        if entity_hints.get("resolved_entities"):
            return ClarificationDecision()

        candidates = self._ambiguous_species_candidates(entity_hints)
        if candidates:
            options = " / ".join(item["label"] for item in candidates[:3])
            return ClarificationDecision(
                required=True,
                reason_code="ambiguous_target_pest",
                slot="Target Pest",
                question=f"I identified multiple possible target pests, please choose one: {options}.",
                candidates=candidates[:3],
            )

        return ClarificationDecision()

    def _ambiguous_species_candidates(self, entity_hints: dict) -> list[dict]:
        species = sorted(
            entity_hints.get("species_candidates") or [],
            key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
        )
        strong = [item for item in species if float(item.get("score") or 0.0) >= self.ENTITY_SCORE_THRESHOLD]
        if len(strong) < 2:
            return []

        first, second = strong[0], strong[1]
        if float(first.get("score") or 0.0) - float(second.get("score") or 0.0) > self.ENTITY_SCORE_MARGIN:
            return []
        first_alias = str(first.get("matched_alias") or "").strip()
        second_alias = str(second.get("matched_alias") or "").strip()
        if first_alias and second_alias and (first_alias in second_alias or second_alias in first_alias):
            return []

        result = []
        seen = set()
        for item in strong:
            canonical = item.get("canonical_name") or item.get("scientific_name")
            if not canonical or canonical in seen:
                continue
            seen.add(canonical)
            result.append(
                {
                    "label": canonical,
                    "value": canonical,
                    "aliases": list(item.get("aliases") or []),
                    "entity_type": item.get("entity_type") or "species",
                    "score": float(item.get("score") or 0.0),
                }
            )
        return result if len(result) >= 2 else []

    @staticmethod
    def _generic_target_query(lowered: str) -> bool:
        return any(
            cue in lowered
            for cue in (
                "the pest",
                "this insect",
                "target species",
                "the target species",
                "target pest",
                "the target pest",
                "the insect",
                "the species",
            )
        )

    @staticmethod
    def _has_resolved_context(skeleton, hints: dict) -> bool:
        if getattr(skeleton, "filters", None):
            return True
        entity_hints = hints.get("entity_hints", {})
        return bool(entity_hints.get("resolved_entities"))
