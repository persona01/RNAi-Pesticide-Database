from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass
class PendingClarification:
    session_key: str
    original_query: str
    ambiguous_slot: str
    candidate_plan: dict
    candidates: list[dict]
    created_at: str
    expires_at: str
    status: str = "open"


class PendingClarificationStore:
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
        candidate_plan: dict,
        candidates: list[dict],
    ) -> PendingClarification:
        now = self._now()
        item = PendingClarification(
            session_key=session_key,
            original_query=original_query,
            ambiguous_slot=ambiguous_slot,
            candidate_plan=candidate_plan,
            candidates=candidates,
            created_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=self.ttl_seconds)).isoformat(),
        )
        self._items[session_key] = item
        return item

    def resolve(self, session_key: str) -> PendingClarification | None:
        item = self._items.get(session_key)
        if not item:
            return None
        item.status = "resolved"
        return item

    def clear(self, session_key: str) -> None:
        self._items.pop(session_key, None)
