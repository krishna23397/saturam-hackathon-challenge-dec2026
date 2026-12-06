"""CH10: `meridian-actions`, a second MCP server holding the destructive (mock) actions.

Kept separate from `meridian-ops` on purpose: least privilege (an MCP client can connect to ops without actions) and
no change to CH08's server. Each tool is annotated destructive, so the harness learns write-ness from MCP itself.
Run: python -m desk.mcp_actions_server   (stdio)
"""

import json

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from desk.ops_actions import ACTIONS_REGISTRY
from desk.tool_gateway import execute_tool

server = MCPServer(name="meridian-actions",
                   instructions="Irreversible Meridian order actions (mock: ledger only). Every call needs permission.")
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)


def _run(name, arguments):
    result = execute_tool(name, json.dumps(arguments), registry=ACTIONS_REGISTRY, challenge="ch10")
    if not result["success"]:
        raise ToolError(f"{result['error']['code']}: {result['error']['message']}")
    return result["data"]


@server.tool(name="cancel_order", description=ACTIONS_REGISTRY["cancel_order"][2], annotations=DESTRUCTIVE)
def cancel_order(order_id: str, reason: str) -> dict:
    return _run("cancel_order", {"order_id": order_id, "reason": reason})


@server.tool(name="issue_refund", description=ACTIONS_REGISTRY["issue_refund"][2], annotations=DESTRUCTIVE)
def issue_refund(order_id: str, amount: int, reason: str) -> dict:
    return _run("issue_refund", {"order_id": order_id, "amount": amount, "reason": reason})


if __name__ == "__main__":
    server.run("stdio")
