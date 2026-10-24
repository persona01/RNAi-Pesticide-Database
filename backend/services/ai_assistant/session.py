from __future__ import annotations

import threading
from contextlib import contextmanager
from uuid import uuid4

from .contracts import SessionState


class SessionStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._states: dict[str, SessionState] = {}

    @contextmanager
    def request(self, session_key: str):
        key = session_key or f"anonymous:{uuid4()}"
        with self._lock:
            state = self._states.get(key, SessionState(session_id=key))
        yield state

    def save(self, session_key: str, state: SessionState):
        with self._lock:
            self._states[session_key] = state

SESSION_STORE = SessionStore()
