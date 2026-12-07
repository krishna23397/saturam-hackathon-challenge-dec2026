"""CH15: a thin AI gateway and tenant isolation (the brief's stretch: "a thin one you write yourself").

FallbackJudge keeps the workflow-judge interface. For each call:
  - a shared per-provider concurrency cap (DESK_PROVIDER_CONCURRENCY, default 8), so 50 sessions queue instead of
    flooding the provider. Without it the CH15 load test had 48 of 50 sessions rejected with HTTP 429;
  - rate limited (HTTP 429): wait (Retry-After if the provider sends it, else exponential backoff with jitter) and
    retry the same provider, up to `attempts` times, then fail over;
  - outage (connection error, timeout, HTTP 5xx): fail over to the next provider at once;
  - anything else (bad request, auth error, a bug in our code): raised at once, never hidden by a failover.
tenant_memory: each tenant's customer memory lives in its own folder; a tenant id can't escape it.
"""

import os
import random
import re
import threading
import time
from pathlib import Path

from desk.llm import SimulatedRateLimit, is_retryable
from desk.long_memory import CustomerMemory

TENANT = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
MAX_WAIT_SECONDS = 20.0
_slots, _slots_lock = {}, threading.Lock()


def provider_slots(name, limit=None):
    """One semaphore per provider name, shared by every FallbackJudge in the process."""
    with _slots_lock:
        if name not in _slots:
            _slots[name] = threading.BoundedSemaphore(limit or int(os.getenv("DESK_PROVIDER_CONCURRENCY", "8")))
        return _slots[name]


def _status(error):
    status = getattr(error, "status_code", None)
    return status if status is not None else getattr(getattr(error, "response", None), "status_code", None)


def is_rate_limited(error):
    return isinstance(error, SimulatedRateLimit) or type(error).__name__ == "RateLimitError" or _status(error) == 429


def is_outage(error):
    status = _status(error)
    return (isinstance(error, (ConnectionError, TimeoutError)) or (isinstance(status, int) and status >= 500)
            or (is_retryable(error) and not is_rate_limited(error)))


def retry_after(error):
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    try:
        return max(0.0, min(float(headers.get("retry-after")), MAX_WAIT_SECONDS))
    except (TypeError, ValueError):
        return None


class FallbackJudge:
    def __init__(self, providers, tenant="default", attempts=3, base_delay=1.0, sleep=time.sleep):
        self.providers, self.tenant = list(providers), tenant  # [(name, judge), ...]
        self.attempts, self.base_delay, self.sleep = max(1, attempts), base_delay, sleep
        self.used, self.failovers, self.retries, self._lock = [], 0, 0, threading.Lock()

    def _wait(self, error, attempt):
        delay = retry_after(error)
        if delay is None:
            delay = min(self.base_delay * 2 ** attempt + random.uniform(0, self.base_delay), MAX_WAIT_SECONDS)
        self.sleep(delay)

    def _call(self, method, *args):
        last = None
        for name, judge in self.providers:
            for attempt in range(self.attempts):
                try:
                    with provider_slots(name):
                        result = getattr(judge, method)(*args)
                    with self._lock:
                        self.used.append(name)
                    return result
                except Exception as error:
                    if not (is_rate_limited(error) or is_outage(error)):
                        raise  # bad input, auth or a bug: surface it, don't hide it behind a failover
                    last = error
                    if is_rate_limited(error) and attempt + 1 < self.attempts:
                        with self._lock:
                            self.retries += 1
                        self._wait(error, attempt)  # the slot is already released while we wait
                        continue
                    break
            with self._lock:
                self.failovers += 1
        raise RuntimeError(f"all providers failed: {type(last).__name__}")

    @property
    def tokens(self):
        return sum(getattr(j, "tokens", 0) for _, j in self.providers)

    def classify(self, request):
        return self._call("classify", request)

    def draft(self, facts, feedback=None):
        return self._call("draft", facts, feedback)

    def critique(self, facts, draft):
        return self._call("critique", facts, draft)


def tenant_memory(tenant, root="memory/tenants"):
    if not TENANT.match(str(tenant or "")):
        raise ValueError("INVALID_TENANT")
    return CustomerMemory(str(Path(root) / tenant))