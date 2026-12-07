"""CH11: durable refund workflow. Scripted model (wiring only); real claims come from scripts/ch11_live.py."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from desk import ops_actions, workflow

LEDGER = Path(tempfile.mkdtemp(prefix="ch11-")) / "ledger.jsonl"
POLICY = {"evidence": [{"citation": "refunds.md#1", "text": "Refunds above Rs 5,000 need a manager."}]}
ORDER_STEPS = ["classify", "fetch_order", "checks", "compute_amount", "route"]


class Crash(Exception):
    pass


def ledger():
    return [json.loads(x) for x in LEDGER.read_text().splitlines()] if LEDGER.exists() else []


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self._old_ledger, ops_actions.LEDGER = ops_actions.LEDGER, LEDGER
        self.addCleanup(setattr, ops_actions, "LEDGER", self._old_ledger)
        LEDGER.unlink(missing_ok=True)
        self.db = os.path.join(tempfile.mkdtemp(), "wf.db")
        self.drafts = []

    def wf(self, **kw):
        return workflow.Workflow(judge=workflow.ScriptedJudge(), conn=workflow.connect(self.db),
                                 search_policies=lambda q: POLICY,
                                 draft_email=lambda to, s, b: self.drafts.append((to, s, b)) or {"saved": True},
                                 sleep=lambda s: None, **kw)

    def start(self, text):
        return workflow.submit(text, conn=workflow.connect(self.db))

    def test_auto_path_refunds_once_and_notifies(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 4,000.")
        self.assertEqual(self.wf().advance(run), "done")
        self.assertEqual([r["amount"] for r in ledger()], [4000])
        self.assertEqual(workflow.step_order(run, workflow.connect(self.db)),
                         ORDER_STEPS + ["execute_refund", "notify", "done"])
        self.assertEqual(len(self.drafts), 1)

    def test_approval_pauses_then_approve_completes(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 7,500.")
        self.assertEqual(self.wf().advance(run), "waiting_approval")
        self.assertEqual(ledger(), [])
        workflow.decide(run, "approve", approver="priya", conn=workflow.connect(self.db))
        self.assertEqual(self.wf().advance(run), "done")  # a NEW worker object: nothing kept in memory
        self.assertEqual([r["amount"] for r in ledger()], [7500])

    def test_edit_the_amount(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 7,500.")
        self.wf().advance(run)
        workflow.decide(run, "edit", amount=6000, conn=workflow.connect(self.db))
        self.wf().advance(run)
        self.assertEqual([r["amount"] for r in ledger()], [6000])
        self.assertIn("6,000", self.drafts[0][2])

    def test_reject_and_over_limit(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 7,500.")
        self.wf().advance(run)
        workflow.decide(run, "reject", conn=workflow.connect(self.db))
        self.wf().advance(run)
        big = self.start("Order MS-10000 arrived damaged, please refund Rs 20,000.")
        self.wf().advance(big)
        self.assertEqual(ledger(), [])
        self.assertIn("not refunded", self.drafts[0][2])
        with self.assertRaises(ValueError):
            workflow.decide(big, "approve", conn=workflow.connect(self.db))  # not waiting: can't be approved

    def test_crash_after_refund_never_refunds_twice(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 4,000.")
        wf = self.wf()
        real = wf._effect

        def crash_after(run_id, step, key, fn):
            if step == "execute_refund":
                fn()  # the refund happens ...
                raise Crash  # ... and the worker dies before recording it
            return real(run_id, step, key, fn)
        wf._effect = crash_after
        wf.retries = 1
        with self.assertRaises(Crash):
            wf.advance(run)
        self.assertEqual(self.wf().advance(run), "done")
        self.assertEqual(len(ledger()), 1, "the ledger idempotency key stops the second refund")

    def test_ten_runs_same_step_order_and_timeline(self):
        orders = set()
        for _ in range(10):
            run = self.start("Order MS-10000 arrived damaged, please refund Rs 100.")
            self.wf().advance(run)
            orders.add(tuple(workflow.step_order(run, workflow.connect(self.db))))
        self.assertEqual(len(orders), 1)
        kinds = [e["kind"] for e in workflow.timeline(run, workflow.connect(self.db))]
        self.assertEqual(kinds[0], "submitted")
        self.assertIn("critique", kinds)

    def test_step_retries_with_backoff_are_recorded(self):
        calls = []

        def flaky(order_id):
            calls.append(order_id)
            if len(calls) == 1:
                raise TimeoutError("db busy")
            from desk.business_tools import get_order
            return get_order(order_id)
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 1,000.")
        self.assertEqual(self.wf(get_order=flaky).advance(run), "done")
        errors = [e for e in workflow.timeline(run, workflow.connect(self.db)) if e["kind"] == "error"]
        self.assertEqual((len(calls), len(errors)), (2, 1))

    def test_refund_beyond_order_total_is_rejected_by_the_fraud_check(self):
        run = self.start("Order MS-10000 arrived damaged, please refund Rs 4,000.")
        self.wf().advance(run)
        again = self.start("Order MS-10000 arrived damaged, please refund Rs 86,000.")
        self.wf().advance(again)
        state = json.loads(workflow.connect(self.db).execute("SELECT state FROM runs WHERE id=?", (again,)).fetchone()[0])
        self.assertEqual(state["route"], "reject")
        self.assertEqual(len(ledger()), 1)


if __name__ == "__main__":
    unittest.main()
