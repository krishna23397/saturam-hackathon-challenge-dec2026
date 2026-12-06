"""CH08: MCP client hub. Connects to every server in a config file and exposes their tools.

The agent no longer knows what a tool does. It discovers tool names, descriptions and JSON schemas
at connect time. Adding a capability means adding a server to config/mcp_servers.json.
"""

import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SEPARATOR = "__"           # server__tool keeps names unique and valid for model providers
MAX_RESULT_CHARS = 24_000  # tool-result hygiene: never let one result flood the context


def _first(obj, *names):
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    raise AttributeError(names)


def _expand(value: str) -> str:
    """Expand ~ and $VARS so config files carry no machine-specific absolute paths."""
    return os.path.expandvars(os.path.expanduser(value))


def load_config(path="config/mcp_servers.json") -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["servers"]


class McpHub:
    def __init__(self, config_path="config/mcp_servers.json", servers: dict | None = None):
        self.servers = servers if servers is not None else load_config(config_path)
        self.sessions: dict[str, ClientSession] = {}
        self.tools: dict[str, tuple[str, object]] = {}   # qualified name -> (server, tool)
        self.failed: dict[str, str] = {}                  # server -> error type, never raw messages
        self._stack = AsyncExitStack()

    async def __aenter__(self):
        for name, spec in self.servers.items():
            if spec.get("disabled"):
                continue
            try:
                await self._connect(name, spec)
            except Exception as error:  # one broken server must not take the agent down
                self.failed[name] = type(error).__name__
        return self

    async def _connect(self, name, spec):
        command = sys.executable if spec["command"] == "python" else _expand(spec["command"])
        params = StdioServerParameters(command=command,
                                       args=[_expand(a) for a in spec.get("args", [])],
                                       cwd=_expand(spec["cwd"]) if spec.get("cwd") else None,
                                       env=spec.get("env"))
        errlog = open("/dev/null", "w")  # keep server stderr out of the terminal; tests can override
        self._stack.callback(errlog.close)
        read, write = await self._stack.enter_async_context(stdio_client(params, errlog=errlog))
        session = await self._stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        self.sessions[name] = session
        for tool in (await session.list_tools()).tools:
            self.tools[f"{name}{SEPARATOR}{tool.name}"] = (name, tool)

    async def __aexit__(self, *exc):
        await self._stack.aclose()

    def definitions(self) -> list[dict]:
        """OpenAI Responses-API function definitions built only from what servers advertised."""
        return [{
            "type": "function",
            "name": qualified,
            "description": tool.description or "",
            "parameters": _first(tool, "input_schema", "inputSchema"),
            "strict": False,
        } for qualified, (_, tool) in self.tools.items()]

    def is_read_only(self, qualified: str) -> bool:
        """CH10: write-ness comes from the server's own MCP annotations. Missing annotation = treated as a write
        (deny by default, the same rule the CH08 scope middleware uses)."""
        if qualified not in self.tools:
            return False
        annotations = getattr(self.tools[qualified][1], "annotations", None)
        if annotations is None:
            return False
        for name in ("read_only_hint", "readOnlyHint"):
            if hasattr(annotations, name):
                return bool(getattr(annotations, name))
        return False

    async def call(self, qualified: str, arguments: dict) -> tuple[bool, str]:
        """Return (is_error, text). Unknown tools are an error result, not an exception."""
        if qualified not in self.tools:
            return True, "UNKNOWN_TOOL: the requested tool is not available"
        server, tool = self.tools[qualified]
        result = await self.sessions[server].call_tool(tool.name, arguments)
        text = "\n".join(part.text for part in result.content if getattr(part, "text", None))
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + "\n[truncated by client]"
        return bool(_first(result, "is_error", "isError")), text
