"""CH12: the pricing auditor as an Agent2Agent (A2A) service. Minimal, standard-library HTTP.

    GET  /.well-known/agent.json   agent card (name, skills, endpoint)
    POST /                         JSON-RPC 2.0 "message/send"; the message has one data part {"lines": [...]}
The reply is a task with one artefact {"findings": [...]}. Bound to 127.0.0.1 only. This follows the A2A shapes we
need (card, message/send, task, artefact); it is not a full SDK implementation (no streaming, no auth): stated as a gap.
"""

import json
import threading
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from desk.multi_agent import PRICING_PROMPT, parse

CARD = {"name": "meridian-pricing-auditor", "description": "Compares order-line prices with the catalogue.",
        "version": "1.0.0", "protocolVersion": "0.3.0", "capabilities": {"streaming": False},
        "defaultInputModes": ["application/json"], "defaultOutputModes": ["application/json"],
        "skills": [{"id": "price-audit", "name": "Price audit", "description": PRICING_PROMPT[:120],
                    "tags": ["pricing", "audit"]}]}


def serve(model, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/.well-known/agent.json":
                return self._send(200, dict(CARD, url=f"http://127.0.0.1:{self.server.server_port}/"))
            self._send(404, {"error": "not found"})

        def do_POST(self):
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0))
                if req.get("method") != "message/send":
                    return self._send(200, {"jsonrpc": "2.0", "id": req.get("id"),
                                            "error": {"code": -32601, "message": "method not found"}})
                part = next(p for p in req["params"]["message"]["parts"] if p.get("kind") == "data")
                lines = part["data"]["lines"]
                if not isinstance(lines, list) or len(lines) > 500:
                    raise ValueError("lines must be a list of at most 500 rows")
                findings = parse(model.call(f"a2a-pricing-{req.get('id')}", PRICING_PROMPT, json.dumps(lines)))
                task = {"kind": "task", "id": str(uuid.uuid4()), "status": {"state": "completed"},
                        "artifacts": [{"artifactId": str(uuid.uuid4()),
                                       "parts": [{"kind": "data", "data": {"findings": findings.get("findings", [])}}]}]}
                self._send(200, {"jsonrpc": "2.0", "id": req.get("id"), "result": task})
            except Exception as error:  # controlled error, never a stack trace
                self._send(200, {"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32602, "message": f"invalid params: {type(error).__name__}"}})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class A2AClient:
    def __init__(self, base_url):
        with urllib.request.urlopen(base_url.rstrip("/") + "/.well-known/agent.json", timeout=10) as r:
            self.card = json.loads(r.read())
        self.url = self.card["url"]

    def audit(self, lines, request_id):
        body = {"jsonrpc": "2.0", "id": request_id, "method": "message/send",
                "params": {"message": {"role": "user", "messageId": str(uuid.uuid4()),
                                       "parts": [{"kind": "data", "data": {"lines": lines}}]}}}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            reply = json.loads(r.read())
        if "error" in reply:
            raise RuntimeError(reply["error"]["message"])
        return reply["result"]["artifacts"][0]["parts"][0]["data"]["findings"]
