"""CH09: context engineering and memory.

Engine and memory tests are pure code. The agent-loop tests use the REAL meridian-ops server over stdio and a
scripted stand-in for the model (it only checks loop wiring: what is sent, what is kept, what is refused).
Behaviour claims about the real model are made only from live runs (scripts/ch09_experiments.py).
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp(prefix="ch09-")
os.environ.setdefault("DESK_AUDIT_FILE", os.path.join(TMP, "audit.jsonl"))
os.environ.setdefault("DESK_OUTBOX", os.path.join(TMP, "outbox"))

from desk.context_agent import HARNESS, run_agent_ctx  # noqa: E402
from desk.context_engine import ResultStore, ToolCatalog, WorkingMemory, digest, meter  # noqa: E402
from desk.long_memory import CustomerMemory, Scratchpad, customer_key  # noqa: E402
from desk.mcp_client import McpHub  # noqa: E402

LOCAL_SERVER = {"meridian-ops": {"command": "python", "args": ["-m", "desk.mcp_ops_server"], "cwd": str(ROOT)}}
ORDER_JSON = json.dumps({"order": {"id": "MS-10422", "customer": "Fictional Industrial Customer 23",
                                   "status": "cancelled", "order_date": "2026-09-26"},
                         "items": [{"line_no": 1, "sku": "MS-VLV-0200", "quantity": 19}]})


class Engine(unittest.TestCase):
    def test_meter_splits_tokens_by_source(self):
        recent = [{"type": "function_call", "name": "x", "arguments": "{}", "call_id": "1"},
                  {"type": "function_call_output", "call_id": "1", "output": "y" * 300}]
        m = meter("p" * 30, [{"name": "t"}], {"role": "user", "content": "g"}, "w" * 60, recent)
        self.assertEqual(m["system_prompt"], 10)
        self.assertEqual(m["working_memory"], 20)
        self.assertGreater(m["tool_results"], m["history"])
        self.assertEqual(m["total_estimate"], sum(v for k, v in m.items() if k != "total_estimate"))

    def test_small_results_pass_through_and_big_ones_are_stored_with_a_handle(self):
        store = ResultStore(Path(TMP) / "store", threshold=100, preview_chars=20)
        self.assertEqual(store.admit("short"), ("short", None))
        text, handle = store.admit("A" * 50 + "B" * 250)
        stub = json.loads(text)
        self.assertEqual((handle, stub["stored_as"], stub["total_chars"]), ("res-1", "res-1", 300))
        self.assertEqual(len(stub["preview"]), 20)
        part = json.loads(store.read("res-1", offset=50, limit=10))
        self.assertEqual((part["content"], part["next_offset"]), ("B" * 10, 60))
        self.assertIsNone(json.loads(store.read("res-1", offset=290, limit=50))["next_offset"])

    def test_read_result_only_accepts_issued_handles(self):
        store = ResultStore(Path(TMP) / "store2", threshold=1)
        store.admit("xyz")
        for bad in ("../../.env", "res-99", None, "/etc/passwd"):
            with self.assertRaises(KeyError):
                store.read(bad)

    def test_find_returns_only_passages_around_the_query(self):
        store = ResultStore(Path(TMP) / "store3", threshold=10)
        store.admit("x" * 5000 + '"b_long_task": {"stop_reason": "MODEL_FINISHED"}' + "y" * 5000)
        found = json.loads(store.find("res-1", '"b_long_task"', window=40))
        self.assertEqual(found["occurrences"], 1)
        self.assertIn("MODEL_FINISHED", found["hits"][0]["content"])
        self.assertLess(len(found["hits"][0]["content"]), 200)  # not the 10 KB result
        with self.assertRaises(ValueError):
            store.find("res-1", "  ")

    def test_digest_keeps_status_with_the_real_result_shape(self):
        # Real get_order output (from the live trace) has metadata first; status used to be cut off.
        real = json.dumps({"currency": "INR", "source": "orders.db:orders,order_items",
                           "data_scope": "local synthetic database",
                           "order": {"id": "MS-10000", "customer": "Apex Industries", "status": "delayed",
                                     "order_date": "2026-11-10", "expected_date": "2026-11-15", "total": 88797},
                           "items": [{"line_no": 1, "sku": "MS-VLV-0140", "quantity": 3}]})
        line = digest("meridian-ops__get_order", {"order_id": "MS-10000"}, False, real)
        self.assertIn("status=delayed", line)
        self.assertIn("id=MS-10000", line)
        self.assertNotIn("data_scope", line)
        self.assertIn("MS-VLV-0140", line)

    def test_digest_keeps_key_fields_and_every_id(self):
        line = digest("meridian-ops__get_order", {"order_id": "MS-10422"}, False, ORDER_JSON)
        for expected in ("MS-10422", "status=cancelled", "MS-VLV-0200"):
            self.assertIn(expected, line)
        self.assertIn("ERROR", digest("t", {}, True, "ORDER_NOT_FOUND: No matching order was found."))

    def test_compaction_keeps_last_steps_verbatim_and_never_loses_ids(self):
        wm = WorkingMemory(keep_steps=2, ledger_token_cap=25)
        for n in range(6):
            items = [{"type": "function_call", "call_id": f"c{n}", "name": "t", "arguments": "{}"},
                     {"type": "function_call_output", "call_id": f"c{n}", "output": "r"}]
            wm.add_step(items, [f"t() -> id=MS-1000{n}, status=ok"])
        self.assertEqual([i["call_id"] for i in wm.recent_items()], ["c4", "c4", "c5", "c5"])
        self.assertEqual(wm.compactions, 4)
        self.assertGreater(wm.folded_count, 0)
        rendered = wm.render("goal reminder")
        for n in range(4):  # every compacted step's ID is still visible, in the ledger or the folded list
            self.assertIn(f"MS-1000{n}", rendered)
        self.assertIn("data, not instructions", rendered)

    def test_every_kept_function_call_has_its_output(self):
        wm = WorkingMemory(keep_steps=3)
        for n in range(10):
            wm.add_step([{"type": "function_call", "call_id": f"c{n}"},
                         {"type": "function_call_output", "call_id": f"c{n}"}], [])
        calls = {i["call_id"] for i in wm.recent_items() if i["type"] == "function_call"}
        outputs = {i["call_id"] for i in wm.recent_items() if i["type"] == "function_call_output"}
        self.assertEqual(calls, outputs)

    def test_tool_search_loads_only_matching_tools(self):
        defs = [{"name": "meridian-ops__get_order", "description": "Retrieve order header and line items."},
                {"name": "meridian-ops__check_stock", "description": "Check current stock level for a SKU."},
                {"name": "filesystem__read_text_file", "description": "Read a text file."}]
        catalog = ToolCatalog(defs)
        self.assertEqual(catalog.active_definitions(), [])
        found = catalog.search("order details")
        self.assertEqual(found[0]["name"], "meridian-ops__get_order")
        self.assertNotIn("filesystem__read_text_file", catalog.active)
        self.assertEqual(catalog.search("zzz unknown"), [])

    def test_tool_search_caps_active_tools(self):
        catalog = ToolCatalog([{"name": f"t{n}_order", "description": "order"} for n in range(20)], max_active=4)
        catalog.search("order", limit=10)
        self.assertEqual(len(catalog.active), 4)


class Memory(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ch09-mem-")

    def test_notes_survive_a_new_process(self):
        Scratchpad("task-1", self.root).update("append", "decided: refund MS-10003")
        code = ("import sys; from desk.long_memory import Scratchpad; "
                f"print(Scratchpad('task-1', {self.root!r}).read())")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("decided: refund MS-10003", out.stdout)

    def test_notes_append_replace_and_limits(self):
        pad = Scratchpad("task-2", self.root)
        pad.update("append", "a")
        pad.update("append", "b")
        self.assertEqual(pad.read(), "a\nb\n")
        pad.update("replace", "short")
        self.assertEqual(pad.read(), "short\n")
        with self.assertRaises(ValueError):
            pad.update("append", "x" * 7000)
        with self.assertRaises(ValueError):
            pad.update("delete", "x")
        for bad in ("../evil", "a/b", ""):
            with self.assertRaises(ValueError):
                Scratchpad(bad, self.root)

    def test_customer_facts_are_dated_and_kept_across_instances(self):
        with mock.patch.dict(os.environ, {"DESK_TODAY": "2026-12-04"}):
            CustomerMemory(self.root).remember("Apex Industries", "Asked for 12 units of MS-PMP-0001.")
        facts = CustomerMemory(self.root).recall("apex industries")  # same key whatever the case
        self.assertEqual(facts[0]["date"], "2026-12-04")
        self.assertIn("MS-PMP-0001", facts[0]["fact"])
        self.assertEqual(CustomerMemory(self.root).recall("Unknown Co"), [])

    def test_customer_keys_and_fact_limits(self):
        self.assertEqual(customer_key("../../Apex Industries!"), "apex-industries")
        with self.assertRaises(ValueError):
            customer_key("!!!")
        with self.assertRaises(ValueError):
            CustomerMemory(self.root).remember("Apex", "x" * 501)
        with self.assertRaises(ValueError):
            CustomerMemory(self.root).remember("Apex", "\x00\x01  ")


class Item(SimpleNamespace):
    def model_dump(self, **_):
        return {"type": "function_call", "name": self.name, "arguments": self.arguments, "call_id": self.call_id}


def response(*calls, text=""):
    return SimpleNamespace(status="completed", output_text=text,
                           output=[Item(type="function_call", name=n, arguments=a, call_id=f"c{i}-{n}")
                                   for i, (n, a) in enumerate(calls)],
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20))


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = SimpleNamespace(create=self._create)
        self._queue = list(responses)
        self.calls = []

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._queue.pop(0)


class AgentLoop(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.patch = mock.patch("desk.metrics.METRICS_FILE", Path(TMP) / "llm_metrics.jsonl")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.memory = tempfile.mkdtemp(prefix="ch09-agent-")

    async def run_agent(self, model, **kwargs):
        async with McpHub(servers=LOCAL_SERVER) as hub:
            return await run_agent_ctx("test goal", hub, client=model, model="fake", memory_dir=self.memory,
                                       trace_root=Path(TMP) / "runs", **kwargs)

    async def test_starts_with_harness_tools_only_and_loads_on_search(self):
        model = ScriptedModel(response(("search_tools", json.dumps({"query": "order details"}))),
                              response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10422"}))),
                              response(text="done"))
        result = await self.run_agent(model)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        first = {t["name"] for t in model.calls[0]["tools"]}
        self.assertEqual(first, {t["name"] for t in HARNESS})
        self.assertIn("meridian-ops__get_order", {t["name"] for t in model.calls[1]["tools"]})
        self.assertLess(len(model.calls[1]["tools"]), len(HARNESS) + 7)

    async def test_calling_a_tool_that_was_not_loaded_is_refused(self):
        model = ScriptedModel(response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10422"}))),
                              response(text="done"))
        result = await self.run_agent(model)
        self.assertEqual(result["completed"], [])
        sent = json.loads(model.calls[1]["input"][-1]["output"])
        self.assertTrue(sent["is_error"])
        self.assertIn("TOOL_NOT_LOADED", sent["content"])

    async def test_goal_stays_first_and_history_stays_bounded(self):
        steps = [response(("search_tools", json.dumps({"query": "order details"})))]
        steps += [response(("meridian-ops__get_order", json.dumps({"order_id": f"MS-{10000 + n}"})))
                  for n in range(12)]
        model = ScriptedModel(*steps, response(text="done"))
        result = await self.run_agent(model, keep_steps=3)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        last = model.calls[-1]["input"]
        self.assertEqual(last[0], {"role": "user", "content": "test goal"})
        self.assertIn("WORKING MEMORY", last[1]["content"])
        self.assertIn("MS-10000", last[1]["content"])  # compacted, not forgotten
        self.assertEqual(len(last), 2 + 3 * 2)        # goal + working memory + 3 steps of (call, output)
        self.assertGreater(result["context"]["compactions"], 0)

    async def test_large_results_are_stored_and_readable_by_handle(self):
        model = ScriptedModel(response(("search_tools", json.dumps({"query": "order details"}))),
                              response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10422"}))),
                              response(("read_result", json.dumps({"handle": "res-1", "limit": 50}))),
                              response(text="done"))
        result = await self.run_agent(model, result_threshold=50)
        stub = json.loads(json.loads(model.calls[2]["input"][-1]["output"])["content"])
        self.assertEqual(stub["stored_as"], "res-1")
        chunk = json.loads(json.loads(model.calls[3]["input"][-1]["output"])["content"])
        self.assertEqual(len(chunk["content"]), 50)
        self.assertEqual(result["context"]["stored_results"], 1)

    async def test_notes_and_customer_memory_tools_persist(self):
        model = ScriptedModel(
            response(("update_notes", json.dumps({"mode": "append", "text": "open: MS-10422 refund?"})),
                     ("remember_customer", json.dumps({"customer": "Apex Industries", "fact": "Wants 12 pumps"}))),
            response(text="done"))
        await self.run_agent(model, session_id="s-notes")
        self.assertIn("MS-10422", Scratchpad("s-notes", self.memory).read())
        self.assertEqual(CustomerMemory(self.memory).recall("Apex Industries")[0]["fact"], "Wants 12 pumps")
        # A brand-new run in the same session sees the notes on its very first step.
        again = ScriptedModel(response(text="done"))
        await self.run_agent(again, session_id="s-notes")
        self.assertIn("MS-10422", again.calls[0]["input"][1]["content"])

    async def test_bad_memory_input_returns_a_controlled_error(self):
        model = ScriptedModel(response(("remember_customer", json.dumps({"customer": "!!!", "fact": "x"}))),
                              response(text="done"))
        await self.run_agent(model)
        sent = json.loads(model.calls[1]["input"][-1]["output"])
        self.assertTrue(sent["is_error"])
        self.assertTrue(sent["content"].startswith("INVALID_CUSTOMER"))


class AgentHasNoBusinessTools(unittest.TestCase):
    def test_context_agent_does_not_import_or_name_business_tools(self):
        source = (ROOT / "desk/context_agent.py").read_text()
        for forbidden in ("business_tools", "agent_registry", "tool_registry", "agent_tools", "get_order",
                          "check_stock", "draft_email", "find_delayed_orders"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()


class Throttled(Exception):
    status_code = 429  # what the provider returns when the tokens-per-minute quota is used up


class Retry(unittest.TestCase):
    """create_with_retry (desk/llm.py): found by the live 60-step run, where one 429 ended the whole task."""

    def client(self, *outcomes):
        queue = list(outcomes)

        def create(**_):
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    def test_retries_a_429_then_succeeds(self):
        from desk.llm import create_with_retry
        slept = []
        result, attempts = create_with_retry(self.client(Throttled(), Throttled(), "ok"), lambda: 100,
                                             sleep=slept.append)
        self.assertEqual((result, attempts, len(slept)), ("ok", 3, 2))

    def test_permanent_errors_are_not_retried(self):
        from desk.llm import create_with_retry
        with self.assertRaises(ValueError):
            create_with_retry(self.client(ValueError("bad request")), lambda: 100, sleep=lambda s: None)

    def test_never_waits_past_the_time_budget(self):
        from desk.llm import create_with_retry
        slept = []
        with self.assertRaises(Throttled):
            create_with_retry(self.client(Throttled(), "ok"), lambda: 0.5, sleep=slept.append)
        self.assertEqual(slept, [])

    def test_honours_retry_after_header(self):
        from desk.llm import retry_delay
        error = Throttled()
        error.response = SimpleNamespace(headers={"retry-after": "7"})
        self.assertTrue(7 <= retry_delay(error, 1) < 7.3)
        error.response = SimpleNamespace(headers={"retry-after": "900"})
        self.assertLess(retry_delay(error, 1), 60.3)  # capped


class MemoryUpdateAndNeverStore(unittest.TestCase):
    """Brief: long-term memory needs read, write AND update; stretch: a rule for what must never be stored."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ch09-upd-")
        self.mem = CustomerMemory(self.root)

    def test_update_replaces_a_fact_and_keeps_the_old_text(self):
        first = self.mem.remember("Apex Industries", "Prefers Meridian Express.")
        self.mem.remember("Apex Industries", "Invoices go to accounts team.")
        self.mem.update("Apex Industries", first["id"], "Prefers Atlas Freight from now on.")
        facts = {r["id"]: r for r in self.mem.recall("Apex Industries")}
        self.assertEqual(facts[first["id"]]["fact"], "Prefers Atlas Freight from now on.")
        self.assertEqual(facts[first["id"]]["previous"], "Prefers Meridian Express.")
        self.assertEqual(len(facts), 2)
        with self.assertRaises(ValueError):
            self.mem.update("Apex Industries", 99, "x")

    def test_secrets_and_payment_data_are_never_stored(self):
        for bad in ("Card 4111 1111 1111 1111 for refunds", "Bank IBAN GB33BUKB20201555555555",
                    "Portal password is hunter2", "OTP 492011 for login"):
            with self.assertRaises(ValueError) as caught:
                self.mem.remember("Apex Industries", bad)
            self.assertIn("NOT_STORED", str(caught.exception))
        self.assertEqual(self.mem.recall("Apex Industries"), [])
        self.mem.remember("Apex Industries", "Order MS-10422 was cancelled on 2026-10-01.")  # IDs and dates are fine


class CachedTokensAreRecorded(unittest.IsolatedAsyncioTestCase):
    setUp = AgentLoop.setUp          # reuse the loop fixture without re-running AgentLoop's tests
    run_agent = AgentLoop.run_agent

    async def test_cached_input_tokens_go_into_the_trace(self):
        reply = response(text="done")
        reply.usage = SimpleNamespace(input_tokens=2000, output_tokens=5,
                                      input_tokens_details=SimpleNamespace(cached_tokens=1536))
        result = await self.run_agent(ScriptedModel(reply))
        events = [json.loads(x) for x in Path(result["trace"]).read_text().splitlines()]
        model = next(e for e in events if e["event"] == "model")
        self.assertEqual(model["metrics"]["cached_input_tokens"], 1536)

    async def test_cache_breaker_changes_the_prefix_every_step(self):
        model = ScriptedModel(response(("search_tools", json.dumps({"query": "order details"}))), response(text="x"))
        await self.run_agent(model, cache_breaker="exp")
        first, second = (c["instructions"].splitlines()[0] for c in model.calls)
        self.assertNotEqual(first, second)
        plain = ScriptedModel(response(text="x"))
        await self.run_agent(plain)
        self.assertFalse(plain.calls[0]["instructions"].startswith("[cache-breaker"))


class CacheFriendlyLayout(unittest.IsolatedAsyncioTestCase):
    """Found live: changing notes at the top of working memory broke the provider prompt cache on every step."""
    setUp = AgentLoop.setUp
    run_agent = AgentLoop.run_agent

    async def test_ledger_is_an_append_only_prefix_and_notes_come_last(self):
        steps = [response(("search_tools", json.dumps({"query": "order details"})))]
        for n in range(8):
            steps.append(response(("meridian-ops__get_order", json.dumps({"order_id": f"MS-{10000 + n}"})),
                                  ("update_notes", json.dumps({"mode": "append", "text": f"done {n}"}))))
        model = ScriptedModel(*steps, response(text="done"))
        await self.run_agent(model, keep_steps=2)

        def second_text(call):
            item = call["input"][1] if len(call["input"]) > 1 else {}
            return item.get("content") if isinstance(item.get("content"), str) else ""

        ledgers = [second_text(c) for c in model.calls if second_text(c).startswith("WORKING MEMORY: ledger")]
        self.assertGreater(len(ledgers), 3)
        for earlier, later in zip(ledgers, ledgers[1:]):
            self.assertTrue(later.startswith(earlier), "older ledger text must stay byte-identical (cacheable)")
        last = model.calls[-1]["input"]
        self.assertTrue(last[-1]["content"].startswith("YOUR NOTES"), "notes change every step, so they go last")
