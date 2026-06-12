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
        super().__init__(f"v16 {resource} capacity timeout")
        self.resource = resource
        self.code = f"V16_{resource.upper()}_CAPACITY_TIMEOUT"


class ResourceBudget:
    def __init__(self):
        self.request = threading.Semaphore(max(1, V16_MAX_REQUESTS_INFLIGHT))
        self.llm = threading.Semaphore(max(1, V16_LLM_MAX_INFLIGHT))
        self.db = threading.Semaphore(max(1, V16_DB_MAX_INFLIGHT))
        self.tool = threading.Semaphore(max(1, V16_TOOL_MAX_INFLIGHT))

    @contextmanager
    def acquire(self, resource: str, timeout: float = 30.0):
        semaphore = getattr(self, resource)
        started = time.perf_counter()
        if not semaphore.acquire(timeout=timeout):
            raise CapacityError(resource)
        try:
            yield round((time.perf_counter() - started) * 1000, 2)
        finally:
            semaphore.release()


RESOURCE_BUDGET = ResourceBudget()
