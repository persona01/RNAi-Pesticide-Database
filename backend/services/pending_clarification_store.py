"""Session-based clarification state with sub-task support."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass
class SlotProvenance:
    """Tracks how a clarification slot was resolved."""
    slot: str
    value: str
    source: str = "user_clarification"
    score: float = 1.0


@dataclass
class PendingClarification:
    session_key: str
    original_query: str
    ambiguous_slot: str
    candidates: list[dict]
    created_at: str
    expires_at: str
    status: str = "open"
    clarification_type: str = "slot"
    options: list[dict] = field(default_factory=list)
    selected_value: str | None = None
    resume_strategy: str = "selected_entity"
    # Multi-task support
    subquestion_id: str | None = None
    pending_slot: str | None = None
    continuation_context: dict = field(default_factory=dict)
    resolved_slots: list[SlotProvenance] = field(default_factory=list)
    slot_provenance: dict[str, SlotProvenance] = field(default_factory=dict)


class PendingClarificationStore:
    """In-memory clarification store with sub-task support.

    Only one open clarification per session at a time (same as before).
    Extended to support sub-task-level slot resolution.
    """

    def __init__(self, ttl_seconds: int = 900):
        self.ttl_seconds = ttl_seconds
        self._items: dict[str, PendingClarification] = {}

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _is_expired(self, item: PendingClarification) -> bool:
        try:
            expires_at = datetime.fromisoformat(item.expires_at)
        except Exception:
            return True
        return expires_at <= self._now()

    def get_open(self, session_key: str) -> PendingClarification | None:
        item = self._items.get(session_key)
        if not item:
            return None
        if item.status != "open" or self._is_expired(item):
            self._items.pop(session_key, None)
            return None
        return item

    def set_open(
        self,
        session_key: str,
        *,
        original_query: str,
        ambiguous_slot: str,
        candidates: list[dict],
        clarification_type: str = "slot",
        options: list[dict] | None = None,
        resume_strategy: str = "selected_entity",
        subquestion_id: str | None = None,
        pending_slot: str | None = None,
        continuation_context: dict | None = None,
    ) -> PendingClarification:
        now = self._now()
        item = PendingClarification(
            session_key=session_key,
            original_query=original_query,
            ambiguous_slot=ambiguous_slot,
            candidates=candidates,
            created_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=self.ttl_seconds)).isoformat(),
            clarification_type=clarification_type,
            options=list(options or []),
            resume_strategy=resume_strategy,
            subquestion_id=subquestion_id,
            pending_slot=pending_slot or ambiguous_slot,
            continuation_context=dict(continuation_context or {}),
        )
        self._items[session_key] = item
        return item

    def resolve(self, session_key: str) -> PendingClarification | None:
        item = self._items.get(session_key)
        if not item:
            return None
        item.status = "resolved"
        return item

    def resolve_with_choice(self, session_key: str, selected_value: str) -> PendingClarification | None:
        item = self._items.get(session_key)
        if not item:
            return None
        item.selected_value = selected_value
        item.status = "resolved"
        return item

    def resolve_with_value(
        self,
        session_key: str,
        slot: str,
        value: str,
        source: str = "user_clarification",
        score: float = 1.0,
    ) -> PendingClarification | None:
        """Resolve a specific slot with provenance tracking."""
        item = self._items.get(session_key)
        if not item:
            return None
        provenance = SlotProvenance(slot=slot, value=value, source=source, score=score)
        item.resolved_slots.append(provenance)
        item.slot_provenance[slot] = provenance
        item.status = "resolved"
        return item

    def clear(self, session_key: str):
        self._items.pop(session_key, None)
