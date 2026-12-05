"""CH08: bearer-token authentication and per-tool scopes for the MCP HTTP transport.

Why this exists: stdio servers run as the user who started them, so the operating system is the
trust boundary. An HTTP server is reachable by anyone who can open a socket, so every request must
prove who it is (401) and every tool call must be allowed for that identity (403).

Tokens are never stored. Only their SHA-256 digests are configured, in the environment variable
MERIDIAN_MCP_TOKENS: {"<sha256 of token>": {"subject": "ops-bot", "scopes": ["ops:read"]}}.
"""

import hashlib
import json
import os
from dataclasses import dataclass

READ = "ops:read"
WRITE = "ops:write"
MAX_BODY_BYTES = 1_000_000


@dataclass(frozen=True)
class Identity:
    subject: str
    scopes: frozenset


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class TokenStore:
    def __init__(self, entries: dict):
        self._entries = {
            key: Identity(value["subject"], frozenset(value["scopes"]))
            for key, value in entries.items()
        }

    @classmethod
    def from_env(cls, variable="MERIDIAN_MCP_TOKENS"):
        raw = os.getenv(variable, "")
        return cls(json.loads(raw) if raw.strip() else {})

    def lookup(self, token: str):
        return self._entries.get(digest(token))


def _response(status, message, headers=()):
    body = json.dumps({"error": message}).encode()
    return status, [(b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()), *headers], body


class ScopeMiddleware:
    """Plain ASGI middleware. Unknown tools require the write scope (deny by default)."""

    def __init__(self, app, store: TokenStore, tool_scopes: dict):
        self.app = app
        self.store = store
        self.tool_scopes = tool_scopes

    async def _reject(self, send, status, message, headers=()):
        status, hdrs, body = _response(status, message, headers)
        await send({"type": "http.response.start", "status": status, "headers": hdrs})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth = headers.get(b"authorization", b"").decode("latin-1")
        if not auth.lower().startswith("bearer ") or len(auth) <= 7:
            return await self._reject(send, 401, "Authentication required",
                                      [(b"www-authenticate", b"Bearer")])
        identity = self.store.lookup(auth[7:].strip())
        if identity is None:
            return await self._reject(send, 401, "Invalid token", [(b"www-authenticate", b"Bearer")])

        body = b""
        if scope["method"] == "POST":
            more = True
            while more:
                message = await receive()
                body += message.get("body", b"")
                more = message.get("more_body", False)
                if len(body) > MAX_BODY_BYTES:
                    return await self._reject(send, 413, "Request too large")
            try:
                payload = json.loads(body) if body else None
            except ValueError:
                return await self._reject(send, 400, "Invalid JSON")
            for message in (payload if isinstance(payload, list) else [payload]):
                if isinstance(message, dict) and message.get("method") == "tools/call":
                    name = (message.get("params") or {}).get("name")
                    needed = self.tool_scopes.get(name, WRITE)
                    if needed not in identity.scopes:
                        return await self._reject(
                            send, 403, f"Scope '{needed}' is required to call '{name}'")

        sent = False

        async def replay():
            nonlocal sent
            if scope["method"] == "POST" and not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        scope = {**scope, "desk_identity": identity.subject}
        return await self.app(scope, replay, send)
