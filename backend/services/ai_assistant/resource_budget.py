from __future__ import annotations

import threading
import time
from contextlib import contextmanager

from config import (
    V16_DB_MAX_INFLIGHT,
    V16_LLM_MAX_INFLIGHT,
    V16_MAX_REQUESTS_INFLIGHT,
    V16_TOOL_MAX_INFLIGHT,
)


class CapacityError(RuntimeError):
    def __init__(self, resource: str):
        super().__init__(f"assistant {resource} capacity timeout")
        self.resource = resource
        self.code = f"V16_{resource.upper()}_CAPACITY_TIMEOUT"


class ResourceCancelledError(RuntimeError):
    def __init__(self, resource: str):
        super().__init__(f"assistant {resource} wait cancelled")
        self.resource = resource
        self.code = "V16_CANCELLED"


class ResourceBudget:
    def __init__(self):
        self.request = threading.Semaphore(max(1, V16_MAX_REQUESTS_INFLIGHT))
        self.llm = threading.Semaphore(max(1, V16_LLM_MAX_INFLIGHT))
        self.db = threading.Semaphore(max(1, V16_DB_MAX_INFLIGHT))
        self.tool = threading.Semaphore(max(1, V16_TOOL_MAX_INFLIGHT))

    @contextmanager
    def acquire(self, resource: str, timeout: float | None = 30.0, *, cancel_event: threading.Event | None = None):
        semaphore = getattr(self, resource)
        started = time.perf_counter()
        if cancel_event is None:
            if not semaphore.acquire(timeout=timeout):
                raise CapacityError(resource)
        else:
            deadline = None if timeout is None else time.monotonic() + timeout
            while True:
                if cancel_event.is_set():
                    raise ResourceCancelledError(resource)
                wait = 0.1 if deadline is None else max(0.0, min(0.1, deadline - time.monotonic()))
                if semaphore.acquire(timeout=wait):
                    break
                if deadline is not None and time.monotonic() >= deadline:
                    raise CapacityError(resource)
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise ResourceCancelledError(resource)
            yield round((time.perf_counter() - started) * 1000, 2)
        finally:
            semaphore.release()


RESOURCE_BUDGET = ResourceBudget()
