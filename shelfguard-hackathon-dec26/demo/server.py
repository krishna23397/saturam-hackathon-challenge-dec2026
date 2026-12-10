"""ShelfGuard enterprise demonstration UI (spec 08). Standard-library HTTP server, local only.

Usage: python -m demo.server DATA_DIR [--port 8765] [--research research]
       [--captures runs/field_capture/visits.csv]

At start it runs the pipeline once (dry run, offline unless MODEL_PROVIDER is set) and serves view models
computed from that run. Same stack as the parent repo's desk_ui.py: no framework, no CDN, strict CSP,
data rendered as text only. Never part of `make eval`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from demo import field_form, replay
from demo.views import Tables, all_views, case_detail, from_run, jsonable

STATIC = Path(__file__).resolve().parent / "static"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
}
VIEW_NAMES = ("executive", "analyst", "key_account", "monitoring", "data_quality", "sales", "observability")
MAX_BODY = 8192
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
    "form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
)


@dataclass
class App:
    tables: Tables
    views: dict[str, Any]
    index: replay.ReplayIndex
    captures: Path
    built_s: float = 0.0
    stores: set[str] = field(default_factory=set)

    @classmethod
    def from_tables(cls, tables: Tables, research_dir: Path | None, captures: Path) -> App:
        started = time.perf_counter()
        views = jsonable(all_views(tables, research_dir))
        app = cls(tables, views, replay.build_index(tables), captures)
        app.stores = {str(s["store_id"]) for s in tables.stores}
        app.built_s = round(time.perf_counter() - started, 3)
        return app


def make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "ShelfGuardDemo"

        def log_message(self, format: str, *args: Any) -> None:  # quiet: no request data in logs
            return

        def _headers(self, code: int, ctype: str, length: int) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self._headers(code, ctype, len(body))
            self.wfile.write(body)

        def _json(self, code: int, value: Any) -> None:
            self._send(
                code,
                json.dumps(jsonable(value), ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def do_GET(self) -> None:
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            path = url.path
            if path in FILES:
                name, ctype = FILES[path]
                return self._send(200, (STATIC / name).read_bytes(), ctype)
            if path == "/api/health":
                return self._json(200, {"ok": True})
            if path == "/api/views":
                return self._json(
                    200, {"views": VIEW_NAMES, "run": app.tables.run_info, "built_s": app.built_s}
                )
            if path.startswith("/api/view/"):
                name = path.removeprefix("/api/view/")
                if name not in app.views:
                    return self._json(404, {"error": "unknown view"})
                return self._json(200, app.views[name])
            if path == "/api/case":
                detail = case_detail(app.tables, q.get("id", ""))
                return self._json(200, detail) if detail else self._json(404, {"error": "unknown deduction"})
            if path == "/api/replay":
                return self._replay(q)
            if path == "/api/field/stores":
                rows = [
                    {
                        "store_id": s["store_id"],
                        "retailer_id": s.get("retailer_id"),
                        "region": s.get("region"),
                        "cluster": s.get("cluster"),
                    }
                    for s in sorted(app.tables.stores, key=lambda s: str(s["store_id"]))
                ]
                return self._json(200, rows)
            if path == "/api/field/agreements":
                try:
                    day = date.fromisoformat(q.get("date", ""))
                except ValueError:
                    return self._json(400, {"error": "date must be YYYY-MM-DD"})
                store = q.get("store", "")
                if store not in app.stores:
                    return self._json(400, {"error": "unknown store id"})
                return self._json(200, field_form.active_agreements(app.tables.terms, store, day))
            return self._json(404, {"error": "not found"})

        def _replay(self, q: dict[str, str]) -> None:
            first = app.index.first
            if first is None:
                return self._json(200, {"error": "no events in this run"})
            try:
                clock = date.fromisoformat(q["clock"]) if q.get("clock") else first
            except ValueError:
                return self._json(400, {"error": "clock must be YYYY-MM-DD"})
            return self._json(200, replay.state_at(app.index, clock))

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path not in ("/api/field/preview", "/api/field/submit"):
                return self._json(404, {"error": "not found"})
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return self._json(413, {"error": "request body missing or too large"})
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json(415, {"error": "send JSON"})
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._json(400, {"error": "invalid JSON"})
            if not isinstance(payload, dict):
                return self._json(400, {"error": "invalid JSON"})
            row, errors = field_form.validate(payload, app.stores)
            if row is None:
                return self._json(422, {"errors": errors})
            agreements = field_form.active_agreements(
                app.tables.terms, row["store_id"], date.fromisoformat(row["date"])
            )
            result: dict[str, Any] = {
                "row": row,
                "agreements": agreements,
                "preview": field_form.preview(row),
            }
            if path == "/api/field/submit":
                result["capture_id"] = field_form.append_capture(row, agreements, app.captures)
                result["written_to"] = str(app.captures)
            return self._json(200, result)

    return Handler


def build_app(data_dir: Path, research_dir: Path | None, captures: Path) -> App:
    from usecase.env import load_env, resolve_provider
    from usecase.pipeline import run_pipeline

    env = load_env()
    run = run_pipeline(
        data_dir,
        dry_run=True,
        provider=resolve_provider(None, env),
        env=env,
        outbox_dir=Path("/tmp/shelfguard_demo_outbox"),
    )
    return App.from_tables(from_run(run), research_dir, captures)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="demo.server")
    p.add_argument("data_dir", type=Path)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--research", type=Path, default=Path("research"))
    p.add_argument("--captures", type=Path, default=field_form.DEFAULT_CAPTURE)
    args = p.parse_args(argv)
    if not args.data_dir.is_dir():
        print(f"DATA_DIR not found: {args.data_dir}", file=sys.stderr)
        return 2
    print(f"running the pipeline on {args.data_dir} (dry run) ...", flush=True)
    started = time.perf_counter()
    app = build_app(args.data_dir, args.research if args.research.is_dir() else None, args.captures)
    print(
        f"ready in {time.perf_counter() - started:.1f} s (views {app.built_s} s). "
        f"Open http://127.0.0.1:{args.port}/",
        flush=True,
    )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(app))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
