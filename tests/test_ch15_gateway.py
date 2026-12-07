"""CH15: provider failover and tenant isolation (no model)."""

import tempfile
import unittest

from desk import gateway, workflow


class Down:
    def classify(self, request):
        raise ConnectionError("outage")


class Gateway(unittest.TestCase):
    def test_failover_is_invisible_to_the_caller(self):
        judge = gateway.FallbackJudge([("primary", Down()), ("secondary", workflow.ScriptedJudge())])
        self.assertEqual(judge.classify("refund Rs 100 on MS-10000")["order_id"], "MS-10000")
        self.assertEqual((judge.failovers, judge.used), (1, ["secondary"]))

    def test_all_providers_down_is_a_controlled_error(self):
        with self.assertRaises(RuntimeError):
            gateway.FallbackJudge([("a", Down()), ("b", Down())]).classify("x")

    def test_tenant_a_cannot_read_tenant_b(self):
        root = tempfile.mkdtemp()
        gateway.tenant_memory("tenant-a", root).remember("Apex Industries", "Prefers Atlas Freight.")
        self.assertEqual(gateway.tenant_memory("tenant-b", root).recall("Apex Industries"), [])
        for bad in ("../tenant-a", "", "A B", "tenant-a/../../x"):
            with self.assertRaises(ValueError):
                gateway.tenant_memory(bad, root)


if __name__ == "__main__":
    unittest.main()
