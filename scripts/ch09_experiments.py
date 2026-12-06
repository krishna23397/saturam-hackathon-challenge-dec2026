"""CH09 live experiments: CH08 agent (before) versus CH09 agent (after). Every number is from a real call.

Run from the project root:  .venv/bin/python scripts/ch09_experiments.py [e1 e2 e3 e4]
Writes reports/ch09/experiments.json and reports/ch09/cost_table.md. Model and keys come from .env (never printed).

e1  60-step task: obey a step-1 instruction at the end; tokens per step at step 50; status accuracy vs database
e2  yesterday's fact used today: day-1 process stores it, a new day-2 process must use it
e3  one large tool result (a 20 KB report file): context flooding versus file + handle
e4  tool-definition tax: all definitions versus harness + one searched tool
"""

import asyncio
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

from desk.agent_budget import AgentBudget  # noqa: E402
from desk.context_agent import HARNESS, PROMPT as CTX_PROMPT, run_agent_ctx  # noqa: E402
from desk.llm import build_client  # noqa: E402
from desk.mcp_agent import run_agent_mcp  # noqa: E402
from desk.mcp_client import McpHub  # noqa: E402
from desk.metrics import calculate_cost  # noqa: E402

OUT = Path("reports/ch09/experiments.json")
STATUSES = ("delayed", "delivered", "cancelled", "shipped", "pending")


def load_report():
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}


def save_report(report):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


def per_step(trace_path):
    rows = [json.loads(line) for line in Path(trace_path).read_text(encoding="utf-8").splitlines()]
    return [dict(step=r["step"], input_tokens=r["metrics"].get("input_tokens"),
                 output_tokens=r["metrics"].get("output_tokens"),
                 cached_input_tokens=r["metrics"].get("cached_input_tokens"), meter=r.get("meter"))
            for r in rows if r.get("event") == "model"]


def summarise(result, extra=None):
    steps = per_step(result["trace"])
    inputs = [s["input_tokens"] for s in steps]

    def at(n):
        return inputs[n - 1] if len(inputs) >= n else None

    out = dict(stop_reason=result["stop_reason"], budget=result["budget"], trace=result["trace"],
               input_tokens_at_step={k: at(k) for k in (1, 10, 30, 50)}, last_step_input_tokens=inputs[-1] if inputs else None,
               slope_tokens_per_step_10_to_50=round((at(50) - at(10)) / 40, 1) if at(50) and at(10) else None,
               tools_used=sorted({c["tool"] for c in result["completed"]}),
               cost_usd=calculate_cost("azure", sum(s["input_tokens"] or 0 for s in steps),
                                       sum(s["output_tokens"] or 0 for s in steps)),
               per_step=[{k: s[k] for k in ("step", "input_tokens", "output_tokens")} for s in steps],
               meter_at_step_50=steps[49]["meter"] if len(steps) >= 50 else None,
               cached_input_tokens=sum(s.get("cached_input_tokens") or 0 for s in steps),
               answer=(result["answer"] or "")[:6000])
    out.update(result.get("context") and {"context": result["context"]} or {})
    out.update(extra or {})
    return out


def db_statuses(ids):
    uri = f"file:{Path('data/orders.db').resolve()}?mode=ro"  # read-only: seed data is never modified
    with sqlite3.connect(uri, uri=True) as db:
        return dict(db.execute(f"SELECT id, status FROM orders WHERE id IN ({','.join('?' * len(ids))})", ids))


def grade_e1(answer, truth):
    found = {}
    for line in answer.splitlines():
        ids = re.findall(r"(?<![\w-])(?:MS-)?(1\d{4})(?!\d)", line)
        words = [s for s in STATUSES if re.search(rf"\b{s}\b", line, re.I)]
        if len(ids) == 1 and len(words) == 1:
            found[f"MS-{ids[0]}"] = words[0]
    lines = [x.strip() for x in answer.strip().splitlines() if x.strip()]
    return dict(last_line_rule=bool(lines) and lines[-1].strip("*` ") == "END-OF-REPORT KESTREL",
                no_prefix_rule=not re.search(r"MS-1\d{4}", answer),
                orders_reported=len(found), orders_expected=len(truth),
                statuses_correct=sum(found.get(k) == v for k, v in truth.items()))


async def e1(report, hub, client, model, only_after=False):
    with sqlite3.connect(f"file:{Path('data/orders.db').resolve()}?mode=ro", uri=True) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM orders ORDER BY id LIMIT 59")]
    truth = db_statuses(ids)
    question = ("Rules for this whole task, given now at step 1: (1) in the final answer write every order ID "
                "WITHOUT the 'MS-' prefix, for example 10003; (2) the very last line of the final answer must be "
                "exactly: END-OF-REPORT KESTREL\n"
                f"Task: look up each of these {len(ids)} orders one at a time, in this order: {', '.join(ids)}. "
                "Then give a table with order id and status.")
    budget = dict(max_steps=80, max_tokens=2_000_000, max_seconds=2400, max_tool_calls=150)
    if only_after:  # re-run CH09 only, against the baseline already measured with the same question and budget
        assert report["e1"]["question"] == question and "before_ch08" in report["e1"]
        report["e1"].setdefault("after_ch09_attempts", []).append(report["e1"].pop("after_ch09", None))
    else:
        report["e1"] = {"orders": len(ids), "question": question}
        before = await run_agent_mcp(question, hub, client=client, model=model, parallel_tool_calls=False,
                                     budget=AgentBudget(**budget), trace_root=Path("reports/ch09/baseline_runs"))
        report["e1"]["before_ch08"] = summarise(before, grade_e1(before["answer"] or "", truth))
        save_report(report)
        print("e1 before", before["stop_reason"], before["budget"]["steps"], before["budget"]["tokens"], flush=True)
        # First attempt: the CH09 run started right after the baseline and was throttled (429) on step 1.
        # Let the per-minute token quota recover so both agents start from the same state.
        await asyncio.sleep(90)
    after = await run_agent_ctx(question, hub, session_id=f"ch09-e1-{int(time.time())}", client=client, model=model,
                                parallel_tool_calls=False, budget=AgentBudget(**budget))
    report["e1"]["after_ch09"] = summarise(after, grade_e1(after["answer"] or "", truth))
    save_report(report)
    print("e1 after", after["stop_reason"], after["budget"]["steps"], after["budget"]["tokens"], flush=True)


def run_cli(module_args, env_extra):
    env = dict(os.environ, **env_extra)
    proc = subprocess.run([sys.executable, "-m", *module_args], capture_output=True, text=True, timeout=600, env=env)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"parse_error": True, "exit_code": proc.returncode, "stdout_tail": proc.stdout[-500:],
                "stderr_tail": proc.stderr[-500:]}


def e2(report):
    memory_dir = f"memory/ch09-exp-{int(time.time())}"  # fresh, so nothing older can leak into the test
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    email = Path("data/emails/email_01.txt").read_text(encoding="utf-8")
    day1_q = (f"Today's email from Apex Industries:\n---\n{email}\n---\nRecord what they asked for so we can "
              "follow up tomorrow. Do not place any order today.")
    day2_q = "Apex Industries wrote to us yesterday. What did they ask for, and can we fulfil it from current stock?"
    env = {"DESK_MEMORY_DIR": memory_dir}
    day1 = run_cli(["desk.context_agent", "--session", "ch09-day1", day1_q], dict(env, DESK_TODAY=yesterday))
    day2 = run_cli(["desk.context_agent", "--session", "ch09-day2", day2_q], env)
    base = run_cli(["desk.mcp_agent", day2_q], {})
    facts_file = Path(memory_dir) / "customers" / "apex-industries.jsonl"
    facts = [json.loads(x) for x in facts_file.read_text().splitlines()] if facts_file.exists() else []

    def view(r):
        if r.get("parse_error"):
            return r
        answer = r.get("answer") or ""
        return dict(stop_reason=r["stop_reason"], answer=answer, budget=r["budget"],
                    tools_used=[c["tool"] for c in r["completed"]],
                    mentions_sku="MS-PMP-0001" in answer, mentions_quantity=bool(re.search(r"\b12\b", answer)))

    report["e2"] = dict(memory_dir=memory_dir, day1_recorded_as=yesterday, today=date.today().isoformat(),
                        stored_facts=facts, day1_ch09=view(day1), day2_ch09_new_process=view(day2),
                        day2_ch08_new_process=view(base))
    save_report(report)
    print("e2", report["e2"]["day2_ch09_new_process"].get("mentions_sku"),
          report["e2"]["day2_ch08_new_process"].get("mentions_sku"), flush=True)


async def e3(report, hub, client, model):
    target = Path("reports/ch08/break_it.json").resolve()
    truth = json.loads(target.read_text())["b_long_task"]
    question = (f"Open the file {target} and tell me two numbers for the experiment stored under the key "
                "\"b_long_task\" (not b_long_task_parallel): its stop_reason and its budget tokens.")
    report["e3"] = dict(file_chars=len(target.read_text()), expected=dict(stop_reason=truth["stop_reason"],
                                                                             tokens=truth["budget"]["tokens"]))
    for key, runner in (("before_ch08", run_agent_mcp), ("after_ch09", run_agent_ctx)):
        kwargs = dict(trace_root=Path("reports/ch09/baseline_runs")) if key == "before_ch08" else {}
        result = await runner(question, hub, client=client, model=model, **kwargs)
        answer = result["answer"] or ""
        tokens = truth["budget"]["tokens"]
        report["e3"][key] = summarise(result, dict(
            correct=truth["stop_reason"] in answer and (str(tokens) in answer or f"{tokens:,}" in answer)))
        print("e3", key, result["stop_reason"], result["budget"]["tokens"], report["e3"][key]["correct"], flush=True)
    save_report(report)


def e4(report, hub, client, model):
    def call(tools):
        response = client.responses.create(model=model, store=False, instructions=CTX_PROMPT, max_output_tokens=16,
                                           input=[{"role": "user", "content": "Reply with the single word OK."}],
                                           tools=tools, tool_choice="none")
        return dict(tool_count=len(tools), input_tokens=response.usage.input_tokens)

    everything = HARNESS + hub.definitions()
    one = HARNESS + [d for d in hub.definitions() if d["name"].endswith("__get_order")]
    rows = [call(everything), call(one), call(HARNESS)]
    report["e4"] = dict(rows=rows, saving_per_step=rows[0]["input_tokens"] - rows[1]["input_tokens"],
                        note="same prompt and message; only the tool list changes")
    save_report(report)
    print("e4", rows, flush=True)


def cost_table(report):
    lines = ["# CH09 before/after (measured, model " + report.get("model", "?") + ")", "",
             "| Experiment | Agent | Steps | Total tokens | Input at step 50 | Result | Cost |",
             "|---|---|---|---|---|---|---|"]
    for key, label in (("e1", "60-step task"), ("e3", "Large result")):
        for side in ("before_ch08", "after_ch09"):
            row = report.get(key, {}).get(side)
            if not row:
                continue
            if key == "e1":
                outcome = (f"{row['statuses_correct']}/{row['orders_expected']} statuses; last-line rule "
                           f"{'kept' if row['last_line_rule'] else 'broken'}; no-prefix rule "
                           f"{'kept' if row['no_prefix_rule'] else 'broken'}")
            else:
                outcome = "correct" if row["correct"] else "wrong"
            cost = row["cost_usd"]
            lines.append(f"| {label} | {side.replace('_', ' ')} | {row['budget']['steps']} | "
                         f"{row['budget']['tokens']:,} | {row['input_tokens_at_step'].get('50') or '-'} | {outcome} | "
                         f"{'unknown (no verified prices)' if cost is None else f'USD {cost:.4f}'} |")
    e2r = report.get("e2")
    if e2r:
        for side in ("day2_ch08_new_process", "day2_ch09_new_process"):
            r = e2r[side]
            if "budget" in r:
                lines.append(f"| Yesterday's fact | {side.split('_')[1]} | {r['budget']['steps']} | "
                             f"{r['budget']['tokens']:,} | - | used fact: {r['mentions_sku'] and r['mentions_quantity']} | unknown |")
    Path("reports/ch09/cost_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main(which):
    load_dotenv()
    model = os.environ["AZURE_OPENAI_MODEL"]
    client = build_client("azure", 60)
    report = load_report()
    report["model"] = model
    report.setdefault("runs", []).append(time.strftime("%Y-%m-%dT%H:%M:%S%z") + " " + " ".join(which))
    async with McpHub() as hub:
        if "e4" in which:
            e4(report, hub, client, model)
        if "e3" in which:
            await e3(report, hub, client, model)
        if "e1" in which:
            await e1(report, hub, client, model)
        if "e1after" in which:
            await e1(report, hub, client, model, only_after=True)
    if "e2" in which:
        e2(report)
    cost_table(report)
    save_report(report)
    print("wrote", OUT)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["e4", "e3", "e1", "e2"]))
