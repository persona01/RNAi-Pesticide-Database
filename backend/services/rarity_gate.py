"""Safety gate for low-confidence rare entities."""

from __future__ import annotations

from dataclasses import dataclass

from .ai_indexes._common import normalize_text


@dataclass
class RarityDecision:
    required: bool = False
    reason_code: str | None = None
    entity_type: str | None = None
    message: str | None = None


class RarityGate:
    """Detect rare or weakly grounded entities that should not be forced into structure."""

    SPECIES_SCORE_THRESHOLD = 0.78

    def evaluate(self, query: str, hints: dict | None = None) -> RarityDecision:
        hints = hints or {}
        entity_hints = hints.get("entity_hints", {})
        species_candidates = sorted(
            entity_hints.get("species_candidates") or [],
            key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
        )
        if not species_candidates:
            return RarityDecision()

        top = species_candidates[0]
        score = float(top.get("score") or 0.0)
        source = str(top.get("source") or "")
        matched_alias = normalize_text(top.get("matched_alias") or "")
        canonical = normalize_text(top.get("canonical_name") or "")
        if source == "literal_query":
            return RarityDecision()
        if score >= self.SPECIES_SCORE_THRESHOLD:
            return RarityDecision()
        if matched_alias and canonical and matched_alias == canonical:
            return RarityDecision()

        return RarityDecision(
            required=True,
            reason_code="low_confidence_rare_entity",
            entity_type="species",
            message="The target entity looks weakly grounded. Avoid forcing a canonical DB route.",
        )
