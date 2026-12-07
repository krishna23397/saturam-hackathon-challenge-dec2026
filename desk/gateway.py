"""CH15: a thin AI gateway and tenant isolation (the brief's stretch: "a thin one you write yourself").

FallbackJudge: same interface as the workflow judges; tries providers in order, records which one answered, and
retries the next on any error, so a provider outage is not visible to the user.
tenant_memory: each tenant's customer memory lives in its own folder; a tenant id can't escape it.
"""

import re
import threading
from pathlib import Path

from desk.long_memory import CustomerMemory

TENANT = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


class FallbackJudge:
    def __init__(self, providers, tenant="default"):
        self.providers, self.tenant = list(providers), tenant  # [(name, judge), ...]
        self.used, self.failovers, self._lock = [], 0, threading.Lock()

    def _call(self, method, *args):
        last = None
        for name, judge in self.providers:
            try:
                result = getattr(judge, method)(*args)
                with self._lock:
                    self.used.append(name)
                return result
            except Exception as error:  # outage, rate limit, timeout: try the next provider
                last = error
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
