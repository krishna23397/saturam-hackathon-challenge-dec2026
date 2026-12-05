"""CH08: MCP server, scopes, client hub and the tool-free agent. No live model calls."""

import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp(prefix="ch08-")
# Set BEFORE importing desk modules: they read these once at import, and server subprocesses inherit them.
os.environ["DESK_AUDIT_FILE"] = os.path.join(TMP, "audit.jsonl")
os.environ["DESK_OUTBOX"] = os.path.join(TMP, "outbox")

from desk.agent_budget import AgentBudget  # noqa: E402
from desk.mcp_auth import READ, WRITE, ScopeMiddleware, TokenStore, digest  # noqa: E402
from desk.mcp_agent import run_agent_mcp  # noqa: E402
from desk.mcp_client import McpHub  # noqa: E402
from desk.mcp_ops_server import TOOL_SCOPES  # noqa: E402

LOCAL_SERVER = {"meridian-ops": {"command": "python", "args": ["-m", "desk.mcp_ops_server"], "cwd": str(ROOT)}}
EXPECTED_TOOLS = {"get_order", "check_stock", "search_catalog", "calculate", "search_policies",
                  "find_delayed_orders", "draft_email"}


class ServerOverStdio(unittest.IsolatedAsyncioTestCase):
    async def test_tools_resources_and_errors(self):
        async with McpHub(servers=LOCAL_SERVER) as hub:
            self.assertEqual({q.split("__", 1)[1] for q in hub.tools}, EXPECTED_TOOLS)
            self.assertEqual(hub.failed, {})

            is_error, text = await hub.call("meridian-ops__get_order", {"order_id": "MS-10422"})
            self.assertFalse(is_error)
            self.assertEqual(json.loads(text)["order"]["id"], "MS-10422")

            is_error, text = await hub.call("meridian-ops__get_order", {"order_id": "MS-99999"})
            self.assertTrue(is_error)
            self.assertIn("ORDER_NOT_FOUND", text)

            is_error, text = await hub.call("meridian-ops__get_order", {"order_id": "../etc/passwd"})
            self.assertTrue(is_error)  # strict contract from CH06 still applies behind MCP

            is_error, text = await hub.call("meridian-ops__calculate", {"expression": "340 * 1875 * 0.88"})
            self.assertFalse(is_error)
            self.assertIn("561000", text)

            is_error, text = await hub.call("meridian-ops__calculate", {"expression": "__import__('os')"})
            self.assertTrue(is_error)  # no arbitrary code

            is_error, text = await hub.call("nope__nothing", {})
            self.assertTrue(is_error)
            self.assertIn("UNKNOWN_TOOL", text)

    async def test_annotations_mark_the_only_write_tool(self):
        async with McpHub(servers=LOCAL_SERVER) as hub:
            hints = {q.split("__", 1)[1]: tool.annotations.read_only_hint if hasattr(tool.annotations, "read_only_hint")
                     else tool.annotations.readOnlyHint for q, (_, tool) in hub.tools.items()}
            self.assertEqual({n for n, ro in hints.items() if not ro}, {"draft_email"})

    async def test_policy_resources_use_an_allow_list(self):
        from desk.mcp_ops_server import server

        os.chdir(ROOT)
        index = json.loads((await server.read_resource("policy://index"))[0].content)
        self.assertIn("returns_2026", index)
        text = (await server.read_resource("policy://returns_2026"))[0].content
        self.assertIn("return", text.lower())
        with self.assertRaises(Exception):
            await server.read_resource("policy://..%2f..%2f.env")

    async def test_prompt_is_discoverable(self):
        from desk.mcp_ops_server import server

        prompts = await server.list_prompts()
        self.assertIn("delay-apology", [p.name for p in prompts])
        result = await server.get_prompt("delay-apology", {"customer": "Apex Industries"})
        self.assertIn("Apex Industries", str(result))

    async def test_unexpected_crashes_do_not_leak_details_to_the_model(self):
        from mcp.server.mcpserver.exceptions import ToolError

        from desk.mcp_ops_server import server

        with mock.patch("desk.mcp_ops_server.execute_tool", side_effect=RuntimeError("secret path /etc/passwd")):
            with self.assertRaises(ToolError) as caught:
                await server.call_tool("get_order", {"order_id": "MS-10422"})
        self.assertNotIn("secret", str(caught.exception))
        self.assertNotIn("/etc/passwd", str(caught.exception))

    async def test_a_broken_server_does_not_stop_the_hub(self):
        servers = {**LOCAL_SERVER, "broken": {"command": "definitely-not-a-program", "args": []}}
        async with McpHub(servers=servers) as hub:
            self.assertIn("broken", hub.failed)
            self.assertIn("meridian-ops__get_order", hub.tools)


class Recorder:
    """Stands in for the MCP application behind the middleware."""

    def __init__(self):
        self.calls = []

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            self.calls.append(scope["type"])
            return
        message = await receive()
        self.calls.append(message["body"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def rpc(method, name=None):
    params = {"name": name, "arguments": {}} if name else {}
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()


async def asgi(app, body=b"", token=None, method="POST"):
    headers = [(b"content-type", b"application/json")]
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode()))
    sent = []
    done = False

    async def receive():
        nonlocal done
        if done:
            return {"type": "http.disconnect"}
        done = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    await app({"type": "http", "method": method, "path": "/mcp", "headers": headers}, receive, send)
    return sent[0]["status"]


class HttpAuthAndScopes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = TokenStore({
            digest("reader"): {"subject": "reader", "scopes": [READ]},
            digest("writer"): {"subject": "writer", "scopes": [READ, WRITE]},
        })
        self.downstream = Recorder()
        self.app = ScopeMiddleware(self.downstream, self.store, TOOL_SCOPES)

    async def test_unauthenticated_requests_are_rejected(self):
        self.assertEqual(await asgi(self.app, rpc("tools/list")), 401)
        self.assertEqual(await asgi(self.app, rpc("tools/list"), token="wrong"), 401)
        self.assertEqual(self.downstream.calls, [])

    async def test_read_token_cannot_call_a_write_tool(self):
        self.assertEqual(await asgi(self.app, rpc("tools/call", "draft_email"), token="reader"), 403)
        self.assertEqual(self.downstream.calls, [])

    async def test_read_token_can_read_and_body_is_replayed_intact(self):
        body = rpc("tools/call", "get_order")
        self.assertEqual(await asgi(self.app, body, token="reader"), 200)
        self.assertEqual(self.downstream.calls, [body])
        self.assertEqual(await asgi(self.app, rpc("tools/list"), token="reader"), 200)

    async def test_write_token_can_write(self):
        self.assertEqual(await asgi(self.app, rpc("tools/call", "draft_email"), token="writer"), 200)

    async def test_unknown_tools_default_to_write_scope(self):
        self.assertEqual(await asgi(self.app, rpc("tools/call", "brand_new_tool"), token="reader"), 403)
        self.assertEqual(await asgi(self.app, rpc("tools/call", "brand_new_tool"), token="writer"), 200)

    async def test_a_batch_cannot_smuggle_a_write_call(self):
        batch = json.dumps([json.loads(rpc("tools/call", "get_order")),
                            json.loads(rpc("tools/call", "draft_email"))]).encode()
        self.assertEqual(await asgi(self.app, batch, token="reader"), 403)

    async def test_malformed_and_oversized_bodies(self):
        self.assertEqual(await asgi(self.app, b"{not json", token="reader"), 400)
        self.assertEqual(await asgi(self.app, b"x" * 1_100_000, token="reader"), 413)

    async def test_every_registered_tool_has_a_scope(self):
        self.assertEqual(set(TOOL_SCOPES), EXPECTED_TOOLS)
        self.assertEqual({t for t, s in TOOL_SCOPES.items() if s == WRITE}, {"draft_email"})

    def test_only_digests_are_stored(self):
        self.assertNotIn("reader", json.dumps(list(self.store._entries)))


class Item(SimpleNamespace):
    def model_dump(self, **_):
        return {"type": "function_call", "name": self.name, "arguments": self.arguments, "call_id": self.call_id}


def response(*calls, text=""):
    return SimpleNamespace(status="completed", output_text=text,
                           output=[Item(type="function_call", name=n, arguments=a, call_id=f"c{i}")
                                   for i, (n, a) in enumerate(calls)],
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20))


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = SimpleNamespace(create=self._create)
        self._queue = list(responses)
        self.seen_tools = None

    def _create(self, **kwargs):
        self.seen_tools = kwargs["tools"]
        return self._queue.pop(0)


class AgentUsesDiscoveredTools(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.patch = mock.patch("desk.metrics.METRICS_FILE", Path(TMP) / "llm_metrics.jsonl")
        self.patch.start()
        self.addCleanup(self.patch.stop)

    async def run_agent(self, model, **kwargs):
        async with McpHub(servers=LOCAL_SERVER) as hub:
            return await run_agent_mcp("test question", hub, client=model, model="fake",
                                       trace_root=Path(TMP) / "runs", **kwargs)

    async def test_agent_calls_a_discovered_tool_and_finishes(self):
        model = ScriptedModel(
            response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10422"}))),
            response(text="Order MS-10422 retrieved."))
        result = await self.run_agent(model)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        self.assertEqual(len(model.seen_tools), 7)
        self.assertEqual(len(result["completed"]), 1)
        events = [json.loads(line) for line in Path(result["trace"]).read_text().splitlines()]
        discovered = next(e for e in events if e["event"] == "tools_discovered")
        self.assertEqual(discovered["count"], 7)
        self.assertGreater(discovered["definition_bytes"], 0)

    async def test_model_asking_for_an_unknown_tool_gets_an_error_not_a_crash(self):
        model = ScriptedModel(response(("made_up_tool", "{}")), response(text="done"))
        result = await self.run_agent(model)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        self.assertEqual(result["completed"], [])

    async def test_malformed_arguments_are_reported_to_the_model(self):
        model = ScriptedModel(response(("meridian-ops__get_order", "not json")), response(text="done"))
        result = await self.run_agent(model)
        self.assertEqual(result["stop_reason"], "MODEL_FINISHED")
        self.assertEqual(result["completed"], [])

    async def test_budget_still_stops_the_loop(self):
        looping = [response(("meridian-ops__get_order", json.dumps({"order_id": "MS-10422"})))
                   for _ in range(10)]
        result = await self.run_agent(ScriptedModel(*looping), budget=AgentBudget(max_identical_calls=1))
        self.assertEqual(result["stop_reason"], "REPEATED_CALL")


class AgentHasNoBusinessTools(unittest.TestCase):
    def test_agent_and_client_do_not_import_or_name_business_tools(self):
        for path in ("desk/mcp_agent.py", "desk/mcp_client.py"):
            source = (ROOT / path).read_text()
            for forbidden in ("business_tools", "agent_registry", "tool_registry", "agent_tools"):
                self.assertNotIn(forbidden, source, f"{path} references {forbidden}")
            for tool in EXPECTED_TOOLS:
                self.assertIsNone(re.search(rf"\b{tool}\b", source), f"{path} hard-codes {tool}")


if __name__ == "__main__":
    unittest.main()


class HttpEndToEnd(unittest.IsolatedAsyncioTestCase):
    """Real sockets, a real uvicorn server and the SDK's real HTTP client. Nothing is mocked or simulated."""

    async def asyncSetUp(self):
        import socket

        import uvicorn

        from desk.mcp_ops_server import build_http_app

        os.chdir(ROOT)
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        self.port = probe.getsockname()[1]
        probe.close()
        store = TokenStore({
            digest("reader-token"): {"subject": "reader", "scopes": [READ]},
            digest("writer-token"): {"subject": "writer", "scopes": [READ, WRITE]},
        })
        self.server = uvicorn.Server(uvicorn.Config(build_http_app(store), host="127.0.0.1", port=self.port,
                                                    log_level="warning"))
        self.task = asyncio.create_task(self.server.serve())
        for _ in range(100):
            if self.server.started:
                break
            await asyncio.sleep(0.05)
        self.assertTrue(self.server.started)
        # The HTTP server runs in this process. In a full-suite run, earlier test modules may have imported
        # desk.agent_tools / desk.tool_gateway before the env vars above were set, so pin the module
        # attributes to the temp dir explicitly (found by the full regression: draft landed in real outbox/).
        from desk import agent_tools, tool_gateway
        self._saved = (agent_tools.OUTBOX, tool_gateway.AUDIT_FILE)
        agent_tools.OUTBOX = Path(os.environ["DESK_OUTBOX"])
        tool_gateway.AUDIT_FILE = Path(os.environ["DESK_AUDIT_FILE"])
        self.outbox = agent_tools.OUTBOX

    async def asyncTearDown(self):
        self.server.should_exit = True
        await self.task
        from desk import agent_tools, tool_gateway
        agent_tools.OUTBOX, tool_gateway.AUDIT_FILE = self._saved

    def connect(self, token):
        import contextlib

        import httpx2
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        @contextlib.asynccontextmanager
        async def opened():
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
                async with streamable_http_client(f"http://127.0.0.1:{self.port}/mcp", http_client=http) as streams:
                    async with ClientSession(streams[0], streams[1]) as session:
                        await session.initialize()
                        yield session

        return opened()

    def drafts(self):
        return sorted(self.outbox.glob("*.json")) if self.outbox.exists() else []

    async def test_reader_can_read_over_http_without_a_session(self):
        async with self.connect("reader-token") as session:
            tools = {t.name for t in (await session.list_tools()).tools}
            self.assertEqual(tools, EXPECTED_TOOLS)
            result = await session.call_tool("get_order", {"order_id": "MS-10422"})
            self.assertFalse(result.is_error)
            self.assertIn("MS-10422", result.content[0].text)

    async def test_no_token_and_wrong_token_are_rejected(self):
        for token in (None, "not-a-token"):
            with self.assertRaises((Exception, BaseExceptionGroup)):
                async with self.connect(token):
                    pass

    async def test_read_token_cannot_write_and_nothing_is_written(self):
        before = len(self.drafts())
        with self.assertRaises((Exception, BaseExceptionGroup)):
            async with self.connect("reader-token") as session:
                await session.call_tool("draft_email", {"to": "x", "subject": "y", "body": "z"})
        self.assertEqual(len(self.drafts()), before)

    async def test_write_token_can_save_exactly_one_unsent_draft(self):
        before = len(self.drafts())
        async with self.connect("writer-token") as session:
            result = await session.call_tool(
                "draft_email", {"to": "Apex Industries", "subject": "CH08 test", "body": "Local draft only."})
            self.assertFalse(result.is_error)
        new = self.drafts()
        self.assertEqual(len(new), before + 1)
        saved = json.loads(new[-1].read_text())
        self.assertFalse(saved["sent"])
        self.assertEqual(saved["status"], "draft")


NODE24 = Path.home() / ".local/opt/node24/bin/node"
FS_BIN = ROOT / "tools/mcp-third-party/node_modules/.bin/mcp-server-filesystem"


@unittest.skipUnless(NODE24.exists() and FS_BIN.exists(),
                     "needs Node 24 and the pinned filesystem server (see tools/mcp-third-party); NOT verified when skipped")
class TwoServersFromConfig(unittest.IsolatedAsyncioTestCase):
    """Real processes: our server plus the unmodified official filesystem server, loaded from the real config."""

    async def test_config_connects_both_servers_and_routes_calls(self):
        cwd = os.getcwd()
        os.chdir(ROOT)  # config paths are relative to the project root, like a real launch
        try:
            async with McpHub("config/mcp_servers.json") as hub:
                self.assertEqual(hub.failed, {})
                self.assertEqual(set(hub.sessions), {"meridian-ops", "filesystem"})
                names = set(hub.tools)
                self.assertIn("meridian-ops__get_order", names)
                self.assertIn("filesystem__list_directory", names)
                is_error, text = await hub.call("filesystem__list_directory",
                                                {"path": str(ROOT / "reports")})
                self.assertFalse(is_error, text)
                self.assertIn("[DIR] ch08", text)
                is_error, text = await hub.call("filesystem__read_text_file", {"path": str(ROOT / ".env")})
                self.assertTrue(is_error, "filesystem server must refuse paths outside ./reports")
        finally:
            os.chdir(cwd)
