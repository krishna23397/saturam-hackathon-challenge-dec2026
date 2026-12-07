"""Desk minimal web UI (standard library only).

Security: binds to 127.0.0.1, so it is never exposed to the internet. Reach it with an SSH tunnel:
    ssh -L 8080:localhost:8080 azureuser@20.106.230.40   then open http://localhost:8080
Every model call is real and capped per process (DESK_UI_MAX_CALLS, default 50) so keys can't be run up.
Output is HTML-escaped; report viewing is restricted to reports/*.json and the two policy pages.
"""
import html
import json
import os
import pathlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = pathlib.Path(__file__).resolve().parent
MAX_CALLS = int(os.environ.get("DESK_UI_MAX_CALLS", "50"))
MAX_INPUT = 1000
DOCS = {"security": "SECURITY.md", "guide": "EVALUATOR_GUIDE.md"}
_calls = 0
_lock = threading.Lock()
_judge = None

CSS = ("body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}"
       "textarea{width:100%;font-size:1rem}pre{background:#f4f4f4;padding:1rem;overflow:auto;white-space:pre-wrap}"
       "button{font-size:1rem;padding:.4rem 1rem}a{color:#0b57d0}.muted{color:#555}")


def page(title, body):
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head>"
            f"<body><header><h1>Desk</h1><nav><a href='/'>Ask</a> | <a href='/doc?n=guide'>Evaluator guide</a> | "
            f"<a href='/doc?n=security'>Security policies</a></nav></header><main>{body}</main></body></html>")


def reports():
    items = sorted((ROOT / "reports").glob("ch1*/*.json"))
    links = "".join(f"<li><a href='/report?p={html.escape(str(p.relative_to(ROOT)))}'>"
                    f"{html.escape(str(p.relative_to(ROOT)))}</a></li>" for p in items)
    return f"<h2>Measured reports (real model runs)</h2><ul>{links or '<li>none found</li>'}</ul>"


def home(result=""):
    form = ("<h2>Ask Desk (one real model call)</h2><form method='post' action='/ask'>"
            "<label for='q'>Customer request</label>"
            f"<textarea id='q' name='q' rows='4' maxlength='{MAX_INPUT}' required>"
            "Refund Rs 500 on MS-10000, cracked</textarea><p><button type='submit'>Classify</button></p></form>"
            f"<p class='muted'>Calls used: {_calls}/{MAX_CALLS}. If you see HTTP 429, the Azure quota is busy: wait and retry.</p>")
    return page("Desk", form + result + reports())


class Handler(BaseHTTPRequestHandler):
    def send(self, body, code=200):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        if url.path == "/":
            return self.send(home())
        if url.path == "/doc":
            name = DOCS.get(qs.get("n", [""])[0])
            if not name or not (ROOT / name).exists():
                return self.send(page("Not found", "<p>Not found</p>"), 404)
            return self.send(page(name, f"<h2>{name}</h2><pre>{html.escape((ROOT / name).read_text('utf-8'))}</pre>"))
        if url.path == "/report":
            p = (ROOT / qs.get("p", [""])[0]).resolve()
            base = (ROOT / "reports").resolve()
            if base not in p.parents or p.suffix != ".json" or not p.is_file():
                return self.send(page("Not found", "<p>Not found</p>"), 404)
            text = json.dumps(json.loads(p.read_text("utf-8")), indent=2, ensure_ascii=False)
            return self.send(page(p.name, f"<h2>{html.escape(p.name)}</h2><pre>{html.escape(text)}</pre>"))
        self.send(page("Not found", "<p>Not found</p>"), 404)

    def do_POST(self):
        global _calls, _judge
        if urlparse(self.path).path != "/ask":
            return self.send(page("Not found", "<p>Not found</p>"), 404)
        length = min(int(self.headers.get("Content-Length", 0) or 0), 8192)
        q = parse_qs(self.rfile.read(length).decode("utf-8", "replace")).get("q", [""])[0].strip()[:MAX_INPUT]
        if not q:
            return self.send(home("<p>Please enter a request.</p>"), 400)
        with _lock:
            if _calls >= MAX_CALLS:
                return self.send(home("<p>Call cap reached for this session (protects the API budget).</p>"), 429)
            _calls += 1
        try:
            if _judge is None:
                from desk.workflow import AzureJudge
                _judge = AzureJudge()
            out = _judge.classify(q)
            res = f"<h3>Result</h3><pre>{html.escape(repr(out))}</pre>"
        except Exception as e:  # show the error type only; never echo config or keys
            res = f"<h3>Model call failed</h3><pre>{html.escape(type(e).__name__)}</pre>"
        self.send(home(res))

    def log_message(self, fmt, *args):  # no request bodies in logs
        print("%s %s" % (self.command, self.path.split("?")[0]), flush=True)


if __name__ == "__main__":
    os.chdir(ROOT)
    port = int(os.environ.get("DESK_UI_PORT", "8080"))
    print(f"Desk UI on http://127.0.0.1:{port} (local only)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()