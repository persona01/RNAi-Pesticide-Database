"""Shared admission and resource guards for assistant requests."""

from __future__ import annotations

import contextlib
import threading
import time
import weakref
from dataclasses import dataclass
from typing import Callable, Iterator

from config import (
    AI_CHAT_TEST_RUNNER_ENABLED,
    ASSISTANT_DB_MAX_INFLIGHT,
    ASSISTANT_QUEUE_TIMEOUT_SECONDS,
    ASSISTANT_TEST_MAX_INFLIGHT,
    ASSISTANT_TOOL_MAX_INFLIGHT,
    APP_ENV,
    LLM_ANSWER_MAX_INFLIGHT,
    LLM_PLANNER_MAX_INFLIGHT,
    LLM_RECOVERY_MAX_INFLIGHT,
    LLM_SYNTHESIS_MAX_INFLIGHT,
)


TEST_RUNNER_HEADER = "X-Assistant-Test-Run"
DEFAULT_POLL_INTERVAL_SECONDS = 0.05


class AssistantCapacityError(RuntimeError):
    def __init__(self, code: str, message: str, *, retryable: bool = True, metadata: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.metadata = dict(metadata or {})


@dataclass
class _GateHandle:
    release_fn: Callable[[], None]
    acquired_at: float
    resource: str
    limit: int
    key: str | None = None
    released: bool = False

    def release(self) -> None:
        if self.released:
            return
        self.released = True
        self.release_fn()


class _SemaphoreGate:
    def __init__(self, limit: int):
        self.limit = max(1, int(limit))
        self._semaphore = threading.Semaphore(self.limit)

    def try_acquire(self, resource: str, *, key: str | None = None) -> _GateHandle | None:
        if not self._semaphore.acquire(blocking=False):
            return None
        return _GateHandle(
            release_fn=self._semaphore.release,
            acquired_at=time.perf_counter(),
            resource=resource,
            limit=self.limit,
            key=key,
        )


_TEST_RUNNER_GATE = _SemaphoreGate(ASSISTANT_TEST_MAX_INFLIGHT)
_LLM_GATES = {
    "planner": _SemaphoreGate(LLM_PLANNER_MAX_INFLIGHT),
    "answer": _SemaphoreGate(LLM_ANSWER_MAX_INFLIGHT),
    "synthesis": _SemaphoreGate(LLM_SYNTHESIS_MAX_INFLIGHT),
    "recovery": _SemaphoreGate(LLM_RECOVERY_MAX_INFLIGHT),
}
_DB_GATE = _SemaphoreGate(ASSISTANT_DB_MAX_INFLIGHT)
_TOOL_GATE = _SemaphoreGate(ASSISTANT_TOOL_MAX_INFLIGHT)

# Session keys come from clients, so this registry must not retain them. The
# weak mapping drops a gate as soon as no running request holds it.
_SESSION_LOCKS: "weakref.WeakValueDictionary[str, threading.Semaphore]" = weakref.WeakValueDictionary()
_SESSION_LOCKS_LOCK = threading.Lock()


def test_runner_enabled() -> bool:
    return AI_CHAT_TEST_RUNNER_ENABLED or APP_ENV not in {"prod", "production"}


def try_acquire_test_runner_gate() -> _GateHandle | None:
    return _TEST_RUNNER_GATE.try_acquire("assistant_test_runner")


def _get_session_gate(session_key: str) -> threading.Semaphore:
    key = str(session_key or "").strip() or "session:default"
    with _SESSION_LOCKS_LOCK:
        gate = _SESSION_LOCKS.get(key)
        if gate is None:
            gate = threading.Semaphore(1)
            _SESSION_LOCKS[key] = gate
        return gate


def try_acquire_session_gate(session_key: str) -> _GateHandle | None:
    gate = _get_session_gate(session_key)
    if not gate.acquire(blocking=False):
        return None
    return _GateHandle(
        release_fn=gate.release,
        acquired_at=time.perf_counter(),
        resource="session",
        limit=1,
        key=session_key,
    )


def acquire_session_gate(session_key: str, *, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> _GateHandle:
    started = time.perf_counter()
    deadline = time.perf_counter() + max(0.0, float(timeout_seconds))
    while True:
        handle = try_acquire_session_gate(session_key)
        if handle:
            return handle
        if time.perf_counter() >= deadline:
            waited_ms = round((time.perf_counter() - started) * 1000, 2)
            raise AssistantCapacityError(
                "QUEUE_TIMEOUT",
                "Assistant request queue timed out while waiting for session capacity.",
                metadata={
                    "resource": "session",
                    "limit": 1,
                    "session_key": str(session_key or ""),
                    "capacity_wait_ms": waited_ms,
                },
            )
        time.sleep(DEFAULT_POLL_INTERVAL_SECONDS)


def try_acquire_llm_gate(purpose: str) -> _GateHandle | None:
    gate = _LLM_GATES.get(str(purpose or "").strip())
    if gate is None:
        return None
    return gate.try_acquire("llm", key=purpose)


def acquire_llm_gate(purpose: str, *, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> _GateHandle:
    started = time.perf_counter()
    deadline = time.perf_counter() + max(0.0, float(timeout_seconds))
    resource = str(purpose or "").strip() or "llm"
    while True:
        handle = try_acquire_llm_gate(resource)
        if handle:
            return handle
        if time.perf_counter() >= deadline:
            waited_ms = round((time.perf_counter() - started) * 1000, 2)
            raise AssistantCapacityError(
                "LLM_CAPACITY_TIMEOUT",
                f"{resource} LLM capacity timed out.",
                metadata={
                    "resource": resource,
                    "limit": _LLM_GATES.get(resource, _LLM_GATES["answer"]).limit,
                    "capacity_wait_ms": waited_ms,
                },
            )
        time.sleep(DEFAULT_POLL_INTERVAL_SECONDS)


def acquire_db_gate(*, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> _GateHandle:
    started = time.perf_counter()
    deadline = time.perf_counter() + max(0.0, float(timeout_seconds))
    while True:
        handle = _DB_GATE.try_acquire("db")
        if handle:
            return handle
        if time.perf_counter() >= deadline:
            waited_ms = round((time.perf_counter() - started) * 1000, 2)
            raise AssistantCapacityError(
                "DB_CAPACITY_TIMEOUT",
                "Database capacity timed out.",
                metadata={"resource": "db", "limit": _DB_GATE.limit, "capacity_wait_ms": waited_ms},
            )
        time.sleep(DEFAULT_POLL_INTERVAL_SECONDS)


def acquire_tool_gate(*, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> _GateHandle:
    started = time.perf_counter()
    deadline = time.perf_counter() + max(0.0, float(timeout_seconds))
    while True:
        handle = _TOOL_GATE.try_acquire("tool")
        if handle:
            return handle
        if time.perf_counter() >= deadline:
            waited_ms = round((time.perf_counter() - started) * 1000, 2)
            raise AssistantCapacityError(
                "TOOL_CAPACITY_TIMEOUT",
                "Tool execution capacity timed out.",
                metadata={"resource": "tool", "limit": _TOOL_GATE.limit, "capacity_wait_ms": waited_ms},
            )
        time.sleep(DEFAULT_POLL_INTERVAL_SECONDS)


@contextlib.contextmanager
def llm_gate(purpose: str, *, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> Iterator[_GateHandle]:
    handle = acquire_llm_gate(purpose, timeout_seconds=timeout_seconds)
    try:
        yield handle
    finally:
        handle.release()


@contextlib.contextmanager
def db_gate(*, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> Iterator[_GateHandle]:
    handle = acquire_db_gate(timeout_seconds=timeout_seconds)
    try:
        yield handle
    finally:
        handle.release()


@contextlib.contextmanager
def tool_gate(*, timeout_seconds: float = ASSISTANT_QUEUE_TIMEOUT_SECONDS) -> Iterator[_GateHandle]:
    handle = acquire_tool_gate(timeout_seconds=timeout_seconds)
    try:
        yield handle
    finally:
        handle.release()
