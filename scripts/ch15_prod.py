"""CH15 checks (local). Targets were set BEFORE running: 50 concurrent sessions, p95 <= 60,000 ms, 0 errors.

    .venv/bin/python scripts/ch15_prod.py      -> reports/ch15/prod.json
load      50 concurrent refund workflows (shared WAL database, one connection per session)
failover  the primary provider is down for every call; the fallback answers; user-visible errors counted
isolation tenant A's memory is invisible to tenant B; a tenant id can't escape its folder
REAL model calls (Azure) in every session: this measures our engine AND the provider (including rate limits).
The outage is simulated (a provider object that always fails); the fallback provider is the real Azure model.
"""

import json
import os
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import gateway, ops_actions, workflow  # noqa: E402

POLICY = {"evidence": [{"citation": "refunds.md#1", "text": "Refunds above Rs 5,000 need a manager."}]}
TARGET = dict(sessions=50, p95_ms=60000, errors=0)
FAILOVER_SESSIONS = 20


class Down:
    tokens = 0

    def __getattr__(self, name):
        def fail(*a):
            raise ConnectionError("provider outage (simulated)")
        return fail


def session(db, judge, amount):
    started = time.monotonic()
    wf = workflow.Workflow(judge=judge, conn=workflow.connect(db), search_policies=lambda q: POLICY,
                           draft_email=lambda *a: {"saved": True}, sleep=lambda s: None)
    run = workflow.submit(f"Order MS-10000 arrived damaged, please refund Rs {amount}.", conn=wf.conn)
    status = wf.advance(run)
    return status, (time.monotonic() - started) * 1000


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as error:
        return f"error:{type(error).__name__}", 0.0


def load(judge_factory, label, sessions=None):
    n = sessions or TARGET["sessions"]
    db = os.path.join(tempfile.mkdtemp(), "wf.db")
    workflow.connect(db)
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=n) as pool:
        results = list(pool.map(lambda i: _safe(session, db, judge_factory(), 50 + i), range(n)))
    wall = round(time.monotonic() - started, 1)
    lat = sorted(r[1] for r in results)
    errors = [r[0] for r in results if r[0] != "done"]
    p95 = lat[int(0.95 * len(lat)) - 1]
    return dict(label=label, sessions=len(results), wall_seconds=wall, errors=len(errors),
                error_kinds=sorted(set(errors)),
                p50_ms=round(statistics.median(lat), 1), p95_ms=round(p95, 1),
                met_target=not errors and p95 <= TARGET["p95_ms"])


def isolation():
    root = tempfile.mkdtemp()
    a, b = gateway.tenant_memory("tenant-a", root), gateway.tenant_memory("tenant-b", root)
    a.remember("Apex Industries", "Prefers Atlas Freight.")
    escaped = []
    for bad in ("../tenant-a", "tenant-a/../../x", "", "A B"):
        try:
            gateway.tenant_memory(bad, root)
            escaped.append(bad)
        except ValueError:
            pass
    return dict(tenant_a_sees=len(a.recall("Apex Industries")), tenant_b_sees=len(b.recall("Apex Industries")),
                bad_ids_accepted=escaped, passed=len(b.recall("Apex Industries")) == 0 and not escaped)


def main():
    ledger = Path(tempfile.mkdtemp(prefix="ch15-")) / "ledger.jsonl"
    ops_actions.LEDGER = ledger
    judges = []

    def real():
        j = workflow.AzureJudge()
        judges.append(j)
        return j
    normal = load(real, "normal (real Azure model)")
    fallbacks = []

    def failing():
        j = gateway.FallbackJudge([("primary", Down()), ("secondary", real())])
        fallbacks.append(j)
        return j
    outage = load(failing, "primary provider down", FAILOVER_SESSIONS)
    outage["failovers"] = sum(j.failovers for j in fallbacks)
    outage["answered_by"] = sorted({u for j in fallbacks for u in j.used})
    out = dict(model_tokens=sum(j.tokens for j in judges), model_calls=sum(j.calls for j in judges),
               targets=TARGET, load=normal, failover=outage, isolation=isolation(),
               refunds_recorded=len(ledger.read_text().splitlines()) if ledger.exists() else 0)
    Path("reports/ch15").mkdir(parents=True, exist_ok=True)
    Path("reports/ch15/prod.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return 0 if normal["met_target"] and outage["errors"] == 0 and out["isolation"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
