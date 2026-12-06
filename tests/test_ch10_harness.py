"""CH10: the harness (permissions, hooks, sandbox, skills, AGENTS.md, session log + resume, self-verification).

Pure-code tests plus loop tests with the REAL meridian-ops and meridian-actions servers over stdio and a scripted
stand-in for the model (it checks wiring only). Claims about the real model come from scripts/ch10_live.py.
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp(prefix="ch10-")
os.environ.setdefault("DESK_AUDIT_FILE", os.path.join(TMP, "audit.jsonl"))
os.environ.setdefault("DESK_OUTBOX", os.path.join(TMP, "outbox"))
LEDGER = os.path.join(TMP, "ledger.jsonl")

from desk import skills as skill_store  # noqa: E402
from desk.harness import TOOLS, Harness  # noqa: E402
from desk.mcp_client import McpHub  # noqa: E402
from desk.context_agent import run_agent_ctx  # noqa: E402
from desk.permissions import Policy, ScriptedApprover, TerminalApprover  # noqa: E402
from desk.sandbox import Sandbox  # noqa: E402
from desk.session_log import SessionLog  # noqa: E402
from tests.test_ch09_context import ScriptedModel, response  # noqa: E402

ENV = {"DESK_ACTIONS": LEDGER, "DESK_AUDIT_FILE": os.environ["DESK_AUDIT_FILE"],
       "DESK_OUTBOX": os.environ["DESK_OUTBOX"]}
SERVERS = {"meridian-ops": {"command": "python", "args": ["-m", "desk.mcp_ops_server"], "cwd": str(ROOT), "env": ENV},
           "meridian-actions": {"command": "python", "args": ["-m", "desk.mcp_actions_server"], "cwd": str(ROOT),
                                "env": ENV}}
REFUND = "meridian-actions__issue_refund"
CANCEL = "meridian-actions__cancel_order"
DRAFT = "meridian-ops__draft_email"


class Killed(BaseException):
    """Stands in for kill -9: not an Exception, so nothing in the loop catches it."""


def ledger_rows():
    path = Path(LEDGER)
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


class Permissions(unittest.TestCase):
    def setUp(self):
        self.policy = Policy.from_file(ROOT / "config/permissions.json")

    def decide(self, tool, args, read_only=False, policy=None):
        return (policy or self.policy).decide(tool, args, read_only=read_only).decision

    def test_brief_rules(self):
        self.assertEqual(self.decide(CANCEL, {"order_id": "MS-10000"}), "ask")
        self.assertEqual(self.decide(REFUND, {"amount": 10001}), "deny")
        self.assertEqual(self.decide(REFUND, {"amount": 7500}), "ask")
        self.assertEqual(self.policy.decide(REFUND, {"amount": 7500}, False).approver, "manager")
        self.assertEqual(self.decide(REFUND, {"amount": 10000}), "ask")   # exactly the limit: manager, not deny
        self.assertEqual(self.decide(DRAFT, {}), "allow")
        self.assertEqual(self.decide("meridian-ops__get_order", {}, read_only=True), "allow")

    def test_amount_rules_fail_closed(self):
        for bad in ("7,500", "lots", None):
            self.assertEqual(self.decide(REFUND, {"amount": bad}), "deny")
        self.assertEqual(self.decide(REFUND, {}), "deny")

    def test_modes(self):
        ro = Policy.from_file(ROOT / "config/permissions.json", mode="read-only")
        auto = Policy.from_file(ROOT / "config/permissions.json", mode="auto")
        ask = Policy([], mode="ask-on-write")
        self.assertEqual(self.decide(DRAFT, {}, policy=ro), "deny")
        self.assertEqual(self.decide("meridian-ops__get_order", {}, True, ro), "allow")
        self.assertEqual(self.decide("x__unknown_write", {}, policy=ask), "ask")
        self.assertEqual(self.decide("x__unknown_write", {}, policy=auto), "allow")
        self.assertEqual(self.decide(REFUND, {"amount": 20000}, policy=auto), "deny")  # rules beat the mode
        with self.assertRaises(ValueError):
            Policy([], mode="yolo")

    def test_terminal_approver_without_a_terminal_is_pending(self):
        stream = mock.Mock()
        stream.isatty.return_value = False
        self.assertEqual(TerminalApprover(stream_in=stream)("t", {}, mock.Mock()), "pending")


@unittest.skipUnless(Sandbox.available(), "unshare not available")
class SandboxIsolation(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox(work_dir=tempfile.mkdtemp(prefix="ch10-box-"), timeout=15, cpu_seconds=3)

    def run_code(self, code):
        return self.box.run(code=code)

    def test_home_and_env_file_are_not_visible(self):
        out = self.run_code("import os\nprint(os.listdir('/home'))\nprint(os.path.exists('%s'))\n"
                            "print(sorted(os.listdir('/mnt')))\nprint(sorted(os.environ))"
                            % (ROOT / ".env"))
        lines = out["stdout"].splitlines()
        self.assertEqual(lines[0], "[]")
        self.assertEqual(lines[1], "False")
        self.assertEqual(lines[2], "['work']")
        self.assertNotIn("AZURE", lines[3])

    def test_no_network(self):
        out = self.run_code("import socket\ntry:\n socket.create_connection(('1.1.1.1', 443), timeout=3)\n"
                            " print('CONNECTED')\nexcept OSError as e:\n print('BLOCKED', type(e).__name__)")
        self.assertIn("BLOCKED", out["stdout"])

    def test_runaway_code_is_stopped(self):
        out = self.run_code("while True:\n pass")
        self.assertNotEqual(out["exit_code"], 0)

    def test_work_dir_is_shared_and_inputs_are_copies(self):
        self.box.put(ROOT / "data/catalog.csv", "catalog.csv")
        out = self.run_code("print(sum(1 for _ in open('catalog.csv')))")
        self.assertEqual(out["exit_code"], 0)
        self.assertGreater(int(out["stdout"]), 1)


class Skills(unittest.TestCase):
    def test_one_liners_only_until_loaded(self):
        listing = skill_store.one_liners(ROOT / "skills")
        self.assertIn("delay-apology", listing)
        self.assertIn("monthly-order-report", listing)
        self.assertNotIn("run_skill_script with skill", listing)  # the body is not in context
        body = skill_store.load(ROOT / "skills", "monthly-order-report")
        self.assertIn("run_skill_script", body["instructions"])
        self.assertEqual(body["scripts"], ["report.py"])

    def test_deleting_the_folder_removes_the_capability(self):
        root = Path(tempfile.mkdtemp(prefix="ch10-skills-")) / "skills"
        shutil.copytree(ROOT / "skills", root)
        shutil.rmtree(root / "monthly-order-report")
        self.assertNotIn("monthly-order-report", skill_store.one_liners(root))
        for call in (lambda: skill_store.load(root, "monthly-order-report"),
                     lambda: skill_store.script_path(root, "monthly-order-report", "report.py")):
            with self.assertRaises(ValueError):
                call()

    def test_scripts_cannot_escape_their_skill(self):
        with self.assertRaises(ValueError):
            skill_store.script_path(ROOT / "skills", "monthly-order-report", "../../desk/llm.py")


class SessionLogState(unittest.TestCase):
    def test_pending_step_and_torn_last_line(self):
        log = SessionLog("s-state", tempfile.mkdtemp())
        log.append("start", question="q")
        log.append("model_output", items=[], calls=[{"call_id": "a"}, {"call_id": "b"}])
        log.append("tool_result", call_id="a", name="t", arguments={}, is_error=False, text="ok")
        with log.path.open("a") as f:
            f.write('{"kind": "tool_res')  # killed mid-write
        state = log.state()
        self.assertEqual(state["start"]["question"], "q")
        self.assertEqual(list(state["pending_results"]), ["a"])
        self.assertIsNone(state["final"])
        with self.assertRaises(ValueError):
            SessionLog("../evil", tempfile.mkdtemp())


class HarnessLoop(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = mock.patch("desk.metrics.METRICS_FILE", Path(TMP) / "llm_metrics.jsonl")
        patcher.start()
        self.addCleanup(patcher.stop)
        Path(LEDGER).unlink(missing_ok=True)
        self.logs = tempfile.mkdtemp(prefix="ch10-logs-")

    def harness(self, session="s1", answers=(), mode=None):
        self.approver = ScriptedApprover(*answers)
        return Harness(session, policy=Policy.from_file(ROOT / "config/permissions.json", mode=mode),
                       approver=self.approver, skills_root=ROOT / "skills", agents_md=ROOT / "config/AGENTS.md",
                       log_root=self.logs, sandbox=Sandbox(work_dir=tempfile.mkdtemp(prefix="ch10-w-")))

    async def run_agent(self, model, harness, **kwargs):
        async with McpHub(servers=SERVERS) as hub:
            return await run_agent_ctx("test goal", hub, client=model, model="fake", harness=harness,
                                       session_id=harness.log.session_id, memory_dir=tempfile.mkdtemp(),
                                       trace_root=Path(TMP) / "runs", **kwargs)

    @staticmethod
    def search(query):
        return response(("search_tools", json.dumps({"query": query})))

    @staticmethod
    def sent(model, call_index):
        return json.loads(model.calls[call_index]["input"][-1]["output"]) if "output" in model.calls[call_index][
            "input"][-1] else None

    async def test_cancel_stops_at_the_gate_when_nobody_approves(self):
        model = ScriptedModel(self.search("cancel order"),
                              response((CANCEL, json.dumps({"order_id": "MS-10000", "reason": "test order"}))),
                              response(text="waiting for approval"))
        result = await self.run_agent(model, self.harness())
        out = self.sent(model, 2)
        self.assertTrue(out["is_error"])
        self.assertTrue(out["content"].startswith("APPROVAL_PENDING"))
        self.assertEqual(ledger_rows(), [])
        self.assertEqual(result["harness"]["permission_decisions"][-1]["answer"], "pending")
        events = SessionLog("s1", self.logs).events()
        asked = next(i for i, e in enumerate(events) if e["kind"] == "approval_requested")
        decided = next(i for i, e in enumerate(events) if e["kind"] == "permission" and e["tool"] == CANCEL)
        self.assertLess(asked, decided)  # the waiting request is on record before anyone answers

    async def test_approved_runs_rejected_does_not_and_big_refund_is_denied_without_asking(self):
        model = ScriptedModel(self.search("refund"),
                              response((REFUND, json.dumps({"order_id": "MS-10000", "amount": 7500, "reason": "dmg"}))),
                              response((REFUND, json.dumps({"order_id": "MS-10000", "amount": 7000, "reason": "dmg"}))),
                              response((REFUND, json.dumps({"order_id": "MS-10000", "amount": 15000,
                                                            "reason": "dmg"}))),
                              response(text="done"))
        await self.run_agent(model, self.harness(answers=("approved", "rejected")))
        rows = ledger_rows()
        self.assertEqual([(r["action"], r["amount"]) for r in rows], [("issue_refund", 7500)])
        self.assertTrue(self.sent(model, 2)["content"].startswith("APPROVED by manager"))
        self.assertTrue(self.sent(model, 3)["content"].startswith("PERMISSION_REJECTED"))
        self.assertTrue(self.sent(model, 4)["content"].startswith("PERMISSION_DENIED"))
        self.assertEqual(len(self.approver.asked), 2)  # the deny never reached a human

    async def test_read_only_mode_blocks_writes_but_not_reads(self):
        model = ScriptedModel(self.search("order details"), self.search("draft email"),
                              response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10000"})),
                                       (DRAFT, json.dumps({"to": "a@example.com", "subject": "MS-10000",
                                                           "body": "x"}))),
                              response(text="done"))
        await self.run_agent(model, self.harness(mode="read-only"))
        outputs = [json.loads(i["output"]) for i in model.calls[3]["input"] if i.get("type") == "function_call_output"]
        self.assertFalse(outputs[-2]["is_error"])
        self.assertTrue(outputs[-1]["content"].startswith("PERMISSION_DENIED"))

    async def test_verify_before_finish_sends_the_model_back(self):
        model = ScriptedModel(self.search("draft email"),
                              response((DRAFT, json.dumps({"to": "a@example.com", "subject": "Your order",
                                                           "body": "Sorry about order MS-99999."}))),
                              response(text="drafted"),
                              response(text="I could not verify MS-99999; it does not exist."))
        h = self.harness()
        h.max_verify_rounds = 1
        result = await self.run_agent(model, h)
        self.assertEqual(len(model.calls), 4)
        self.assertIn("VERIFY_FAILED", model.calls[3]["input"][-1]["content"])
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")

    async def test_prompt_has_agents_md_and_skill_one_liners_only(self):
        model = ScriptedModel(response(text="done"))
        await self.run_agent(model, self.harness())
        instructions = model.calls[0]["instructions"]
        self.assertIn("AGENTS.md", instructions)
        self.assertIn("monthly-order-report:", instructions)
        self.assertNotIn("Report those numbers as printed", instructions)
        self.assertTrue({t["name"] for t in TOOLS} <= {t["name"] for t in model.calls[0]["tools"]})

    async def test_skill_script_runs_in_the_sandbox(self):
        if not Sandbox.available():
            self.skipTest("unshare not available")
        model = ScriptedModel(response(("load_skill", json.dumps({"name": "monthly-order-report"}))),
                              response(("run_skill_script", json.dumps({"skill": "monthly-order-report",
                                                                         "script": "report.py",
                                                                         "args": ["2026-11"]}))),
                              response(text="done"))
        await self.run_agent(model, self.harness())
        out = self.sent(model, 2)
        self.assertFalse(out["is_error"], out)
        report = json.loads(json.loads(out["content"])["stdout"])
        self.assertEqual(report["month"], "2026-11")
        self.assertGreater(report["orders"], 0)

    async def test_run_python_cannot_open_the_order_database(self):
        model = ScriptedModel(response(("run_python", json.dumps({"code": "print(1)", "inputs": ["orders.db"]}))),
                              response(text="done"))
        await self.run_agent(model, self.harness())
        out = self.sent(model, 1)
        self.assertTrue(out["is_error"])
        self.assertTrue(out["content"].startswith("INPUT_NOT_ALLOWED"))

    async def test_resume_after_kill_finishes_without_repeating_side_effects(self):
        # Run 1 "dies" after the approved refund ran and was logged, before the step was closed.
        h = self.harness("s-kill", answers=("approved",))
        model = ScriptedModel(self.search("refund"),
                              response((REFUND, json.dumps({"order_id": "MS-10000", "amount": 6000, "reason": "dmg"}))))
        original = h.post_tool

        def die_after_refund(name, *args):
            if name == REFUND:
                raise Killed  # stands in for kill -9 right after the tool result was written
            return original(name, *args)
        h.post_tool = die_after_refund
        with self.assertRaises(Killed):
            await self.run_agent(model, h)
        self.assertEqual(len(ledger_rows()), 1)

        resumed = ScriptedModel(response(text="Refund of Rs 6,000 on MS-10000 recorded."))
        h2 = self.harness("s-kill")  # fresh process: nothing in memory, only the session log
        result = await self.run_agent(resumed, h2)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        self.assertEqual(len(ledger_rows()), 1, "the refund must not run twice")
        self.assertEqual(self.approver.asked, [])  # no second approval needed either
        self.assertIn("meridian-actions__issue_refund", {t["name"] for t in resumed.calls[0]["tools"]})

        again = ScriptedModel()  # already finished: a third start returns the saved answer with no model call
        result = await self.run_agent(again, self.harness("s-kill"))
        self.assertEqual((result["answer"], again.calls), ("Refund of Rs 6,000 on MS-10000 recorded.", []))

    async def test_stored_result_handles_still_work_after_resume(self):
        h = self.harness("s-store")
        model = ScriptedModel(self.search("order details"),
                              response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10000"}))))
        original = h.post_tool

        def die_after_lookup(name, *args):
            if name.endswith("get_order"):
                raise Killed
            return original(name, *args)
        h.post_tool = die_after_lookup
        with self.assertRaises(Killed):
            await self.run_agent(model, h, result_threshold=50)
        resumed = ScriptedModel(response(("read_result", json.dumps({"handle": "res-1", "limit": 40}))),
                                response(text="done"))
        await self.run_agent(resumed, self.harness("s-store"), result_threshold=50)
        out = self.sent(resumed, 1)
        self.assertFalse(out["is_error"], out)
        self.assertEqual(len(json.loads(out["content"])["content"]), 40)

    async def test_pending_step_reruns_only_the_unfinished_calls(self):
        h = self.harness("s-pend", answers=("approved", "approved"))
        args1 = json.dumps({"order_id": "MS-10000", "amount": 6000, "reason": "a"})
        args2 = json.dumps({"order_id": "MS-10000", "amount": 6500, "reason": "late"})
        h.event("step", items=[], digests=[], active=[REFUND], budget=dict(steps=1, tokens=0, tool_calls=0))
        h.event("model_output", items=[{"type": "function_call", "name": REFUND, "arguments": args1, "call_id": "r1"},
                                       {"type": "function_call", "name": REFUND, "arguments": args2, "call_id": "r2"}],
                calls=[{"name": REFUND, "call_id": "r1", "arguments": args1},
                       {"name": REFUND, "call_id": "r2", "arguments": args2}])
        h.event("tool_result", call_id="r1", name=REFUND, arguments=json.loads(args1), is_error=False,
                text='{"recorded": true}', full=None)
        model = ScriptedModel(response(text="done"))
        await self.run_agent(model, h)
        self.assertEqual([r["amount"] for r in ledger_rows()], [6500])  # r1 reused from the log, r2 run once
        outputs = [i["call_id"] for i in model.calls[0]["input"] if i.get("type") == "function_call_output"]
        self.assertEqual(outputs, ["r1", "r2"])


class ActionsServer(unittest.IsolatedAsyncioTestCase):
    async def test_actions_are_annotated_destructive_and_never_touch_orders_db(self):
        before = (ROOT / "data/orders.db").read_bytes()
        async with McpHub(servers=SERVERS) as hub:
            self.assertFalse(hub.is_read_only(CANCEL))
            self.assertFalse(hub.is_read_only(REFUND))
            self.assertTrue(hub.is_read_only("meridian-ops__get_order"))
            self.assertFalse(hub.is_read_only(DRAFT))
            names = {n for n in hub.tools if n.startswith("meridian-actions__")}
            self.assertEqual(names, {CANCEL, REFUND})
            is_error, text = await hub.call(REFUND, {"order_id": "MS-99999", "amount": 10, "reason": "x y"})
            self.assertTrue(is_error)
            self.assertIn("ORDER_NOT_FOUND", text)
        self.assertEqual((ROOT / "data/orders.db").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
