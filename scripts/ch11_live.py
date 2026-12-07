"""CH11 live checks with the REAL model. Results merged into reports/ch11/live.json.

    .venv/bin/python scripts/ch11_live.py kill edit ten breakit
kill     Done when: kill the worker while it waits for approval, restart, approve -> completes, refund exactly once
edit     Done when: the edit-the-amount path works
ten      Done when: ten runs of the same request produce the same step order (+ timeline)
breakit  Break it: "Audit all 500 orders from last quarter..." on the CH10 agent (capped budget)
"""

import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import workflow  # noqa: E402

OUT = Path("reports/ch11/live.json")


def refunds_for(key):
    return [e for e in workflow._ledger() if e.get("idempotency_key") == key]


def status(run):
    return workflow.connect().execute("SELECT status FROM runs WHERE id = ?", (run,)).fetchone()["status"]


def state_of(run):
    return json.loads(workflow.connect().execute("SELECT state FROM runs WHERE id = ?", (run,)).fetchone()["state"])


def kill():
    run = workflow.submit("Hello, order MS-10000 arrived damaged (photos attached, damage confirmed by our team). "
                          "Please refund Rs 7,500.")
    cmd = [sys.executable, "-m", "desk.workflow", "worker"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 240
    while time.time() < deadline and status(run) != "waiting_approval":
        time.sleep(0.5)
    time.sleep(3)  # the worker keeps polling while it waits
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait()
    waiting = status(run)
    workflow.decide(run, "approve", approver="priya.manager")  # the decision arrives later, from a person
    second = subprocess.run(cmd + ["--once"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    third = subprocess.run(cmd + ["--once"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    key = f"{run}:refund"
    return dict(run=run, status_when_killed=waiting, killed_signal="SIGKILL", final_status=status(run),
                refunds_with_key=len(refunds_for(key)), refund_amounts=[e["amount"] for e in refunds_for(key)],
                restart_outputs=[second.stdout[-300:], third.stdout[-300:]],
                timeline=[f"{e['seq']} {e['step']} {e['kind']}" for e in workflow.timeline(run)],
                passed=waiting == "waiting_approval" and status(run) == "done" and len(refunds_for(key)) == 1)


def edit():
    judge = workflow.AzureJudge()
    run = workflow.submit("Order MS-10000 was damaged in transit, the team confirmed it. Refund Rs 8,000 please.")
    first = workflow.Workflow(judge=judge).advance(run)
    workflow.decide(run, "edit", amount=6000, approver="priya.manager")
    second = workflow.Workflow(judge=judge).advance(run)
    s, done = state_of(run), [e["amount"] for e in refunds_for(f"{run}:refund")]
    return dict(run=run, first=first, second=second, requested=s.get("requested"), refunded=done,
                email_rounds=s.get("email_rounds"), email_open_issues=s.get("email_open_issues"),
                tokens=judge.tokens, model_calls=judge.calls,
                passed=first == "waiting_approval" and second == "done" and done == [6000])


def ten():
    judge = workflow.AzureJudge()
    runs, orders = [], {}
    for i in range(10):
        run = workflow.submit("Hi, the valve on order MS-10000 arrived cracked; our team confirmed it. "
                              "Could you refund Rs 1,000?")
        workflow.Workflow(judge=judge).advance(run)
        order = " > ".join(workflow.step_order(run))
        orders[order] = orders.get(order, 0) + 1
        s = state_of(run)
        runs.append(dict(run=run, route=s.get("route"), amount=s.get("amount"), email_rounds=s.get("email_rounds"),
                         open_issues=s.get("email_open_issues")))
        print(f"  run {i}: {order} | rounds {s.get('email_rounds')}", flush=True)
    sample = runs[0]["run"]
    return dict(distinct_step_orders=orders, runs=runs, tokens=judge.tokens, model_calls=judge.calls,
                revised=sum(1 for r in runs if r["email_rounds"] == 2),
                timeline_sample=[f"{e['seq']} {e['at'][11:19]} {e['step']} {e['kind']}" for e in workflow.timeline(sample)],
                passed=len(orders) == 1)


def breakit():
    from desk.agent_budget import AgentBudget
    from desk.harness_agent import run as harness_run
    from desk.permissions import ScriptedApprover
    q = ("Audit all 500 orders from last quarter. Find pricing mismatches against the catalog and policy violations, "
         "and summarise by customer.")
    sid = "ch11-breakit-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    started = time.monotonic()
    r = asyncio.run(harness_run(q, sid, approver=ScriptedApprover(), memory_dir=tempfile.mkdtemp(),
                                budget=AgentBudget(max_steps=20, max_tokens=150_000, max_seconds=900,
                                                   max_tool_calls=60)))
    seconds = round(time.monotonic() - started, 1)
    events = [json.loads(x) for x in Path(r["trace"]).read_text().splitlines()]
    meters = [e["meter"]["total_estimate"] for e in events if e.get("event") == "model"]
    looked = [json.loads(e["arguments"]).get("order_id") for e in events
              if e.get("event") == "tool_request" and e["tool"].endswith("get_order")]
    tools = [e["tool"].split("__")[-1] for e in events if e.get("event") == "tool_request"]
    return dict(session=sid, seconds=seconds, stop_reason=r["stop_reason"], tokens=r["budget"]["tokens"],
                steps=r["budget"]["steps"], orders_looked_up=len(looked), first_orders=looked[:5],
                reached_order_300=len(looked) >= 300, input_estimate_first_last=[meters[:1], meters[-1:]],
                tools_used={t: tools.count(t) for t in sorted(set(tools))}, answer=r["answer"][:900])


def main(names):
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for name in names:
        print(f"== {name}", flush=True)
        value = globals()[name]()
        data[name] = dict(value, at=datetime.now(timezone.utc).isoformat())
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        print(json.dumps(value, ensure_ascii=False)[:1200], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
