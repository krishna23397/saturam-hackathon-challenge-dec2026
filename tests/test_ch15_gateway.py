"""CH15: provider failover, rate-limit backoff, concurrency cap and tenant isolation (no model)."""

import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

from desk import gateway, workflow
from desk.llm import SimulatedRateLimit


class Down:
    def classify(self, request):
        raise ConnectionError("outage")


class Throttled:
    """Rate-limited for the first `failures` calls, then answers."""

    def __init__(self, failures, error=None):
        self.failures, self.calls, self.error = failures, 0, error

    def classify(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error or SimulatedRateLimit("429")
        return {"order_id": "MS-10000"}


class Broken:
    def classify(self, request):
        raise ValueError("bug in our code")


class Gateway(unittest.TestCase):
    def test_failover_is_invisible_to_the_caller(self):
        judge = gateway.FallbackJudge([("primary", Down()), ("secondary", workflow.ScriptedJudge())])
        self.assertEqual(judge.classify("refund Rs 100 on MS-10000")["order_id"], "MS-10000")
        self.assertEqual((judge.failovers, judge.used), (1, ["secondary"]))

    def test_all_providers_down_is_a_controlled_error(self):
        with self.assertRaises(RuntimeError):
            gateway.FallbackJudge([("a", Down()), ("b", Down())]).classify("x")

    def test_rate_limit_backs_off_and_retries_the_same_provider(self):
        waits, p = [], Throttled(2)
        judge = gateway.FallbackJudge([("p", p), ("s", Down())], sleep=waits.append, base_delay=1.0)
        self.assertEqual(judge.classify("x")["order_id"], "MS-10000")
        self.assertEqual((judge.used, judge.retries, judge.failovers, p.calls), (["p"], 2, 0, 3))
        self.assertTrue(1.0 <= waits[0] < 2.0 and 2.0 <= waits[1] < 3.0)  # exponential with jitter

    def test_retry_after_header_is_honoured(self):
        error = SimulatedRateLimit("429")
        error.response = SimpleNamespace(headers={"retry-after": "3"})
        waits = []
        gateway.FallbackJudge([("p", Throttled(1, error))], sleep=waits.append).classify("x")
        self.assertEqual(waits, [3.0])

    def test_persistent_rate_limit_fails_over(self):
        judge = gateway.FallbackJudge([("p", Throttled(99)), ("s", workflow.ScriptedJudge())],
                                      sleep=lambda s: None)
        self.assertEqual(judge.classify("refund Rs 100 on MS-10000")["order_id"], "MS-10000")
        self.assertEqual((judge.used, judge.failovers, judge.retries), (["s"], 1, 2))

    def test_bugs_are_not_hidden_by_failover(self):
        backup = Throttled(0)
        with self.assertRaises(ValueError):
            gateway.FallbackJudge([("p", Broken()), ("s", backup)]).classify("x")
        self.assertEqual(backup.calls, 0)

    def test_concurrency_cap_is_shared_across_judges(self):
        gateway.provider_slots("cap-test", 2)
        state = {"now": 0, "max": 0}
        lock = threading.Lock()

        class Slow:
            def classify(self, request):
                with lock:
                    state["now"] += 1
                    state["max"] = max(state["max"], state["now"])
                time.sleep(0.05)
                with lock:
                    state["now"] -= 1
                return {}

        threads = [threading.Thread(target=gateway.FallbackJudge([("cap-test", Slow())]).classify, args=("x",))
                   for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(state["max"], 2)

    def test_tenant_a_cannot_read_tenant_b(self):
        root = tempfile.mkdtemp()
        gateway.tenant_memory("tenant-a", root).remember("Apex Industries", "Prefers Atlas Freight.")
        self.assertEqual(gateway.tenant_memory("tenant-b", root).recall("Apex Industries"), [])
        for bad in ("../tenant-a", "", "A B", "tenant-a/../../x"):
            with self.assertRaises(ValueError):
                gateway.tenant_memory(bad, root)


if __name__ == "__main__":
    unittest.main()