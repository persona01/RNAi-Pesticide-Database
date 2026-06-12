from __future__ import annotations

import threading
from contextlib import contextmanager
from uuid import uuid4

from .contracts import SessionState


class SessionStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._states: dict[str, SessionState] = {}
        self._session_locks: dict[str, threading.Lock] = {}

    @contextmanager
    def request(self, session_key: str):
        key = session_key or f"anonymous:{uuid4()}"
        with self._lock:
            gate = self._session_locks.setdefault(key, threading.Lock())
        gate.acquire()
        try:
            with self._lock:
                state = self._states.get(key, SessionState(session_id=key))
            yield state
        finally:
            gate.release()

    def save(self, session_key: str, state: SessionState):
        with self._lock:
            self._states[session_key] = state

    def get(self, session_key: str) -> SessionState:
        with self._lock:
            return self._states.get(session_key, SessionState(session_id=session_key))


SESSION_STORE = SessionStore()
