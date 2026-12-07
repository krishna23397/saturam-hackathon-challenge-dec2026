"""CH12: orchestrator wiring, A2A protocol shapes, failure handling, scoring. Scripted model (no LLM)."""

import json
import unittest

from desk import a2a_pricing, multi_agent


class ExactModel:
    """Scripted stand-in: the pricing 'agent' compares the numbers exactly. Checks wiring, not model quality."""

    def __init__(self, fail_first=None):
        self.usage, self.fail_first, self.seen = {}, fail_first, []

    def call(self, agent, instructions, text, max_tokens=4000):
        self.usage.setdefault(agent, dict(calls=0, input=len(text) // 4, output=10, seconds=0))["calls"] += 1
        self.seen.append(agent)
        if self.fail_first and agent == self.fail_first:
            self.fail_first = None
            raise TimeoutError("subagent timed out")
        if instructions.startswith("You are a pricing"):
            rows = json.loads(text)
            return json.dumps({"findings": [dict(order_id=r["order_id"], line_no=r["line_no"], sku=r["sku"],
                                                 charged=r["unit_price"], catalog=r["catalog_price"])
                                            for r in rows if r["unit_price"] != r["catalog_price"]]})
        if instructions.startswith("You are a policy"):
            return json.dumps({"findings": []})
        return "summary"


class MultiAgent(unittest.TestCase):
    orders = multi_agent.load_orders("MS-10000", 30)

    def test_planted_mismatches_found_and_verified(self):
        result = multi_agent.run_multi(ExactModel(), self.orders, "policy text", batch_size=10, workers=3)
        self.assertEqual(result["score"]["found"], 10)
        self.assertTrue(all(v["confirmed"] for v in result["verified_sample"]))
        self.assertEqual(result["batches"], 3)

    def test_subagents_get_isolated_inputs_and_compact_reports(self):
        model = ExactModel()
        multi_agent.run_multi(model, self.orders, "policy", batch_size=10)
        self.assertIn("summariser", model.seen)
        self.assertEqual(len({a for a in model.seen if a.startswith("pricing-")}), 3)  # one fresh context per batch

    def test_a_crashed_subagent_is_retried(self):
        model = ExactModel(fail_first="pricing-1")
        result = multi_agent.run_multi(model, self.orders, "policy", batch_size=10)
        self.assertEqual(result["partial"], [])
        self.assertEqual(result["score"]["found"], 10)

    def test_a2a_card_and_message_send(self):
        server = a2a_pricing.serve(ExactModel())
        self.addCleanup(server.shutdown)
        client = a2a_pricing.A2AClient(f"http://127.0.0.1:{server.server_port}")
        self.assertEqual(client.card["name"], "meridian-pricing-auditor")
        found = client.audit(multi_agent.line_rows(self.orders[10:20]), "t1")
        self.assertTrue({f"MS-100{n}" for n in range(10, 20)} <= {f["order_id"] for f in found})
        with self.assertRaises(RuntimeError):
            client.audit("not a list", "t2")

    def test_score_counts_misses_and_false_positives(self):
        s = multi_agent.score([{"order_id": "MS-10010", "line_no": 1}, {"order_id": "MS-10099", "line_no": 3},
                               {"order_id": "MS-10011", "line_no": "x"}])
        self.assertEqual((s["found"], len(s["missed"]), s["false_positives"]), (1, 9, [["MS-10099", 3]]))


if __name__ == "__main__":
    unittest.main()
