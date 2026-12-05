"""CH08 live checks and Break-it experiments. Every number written here comes from a real call.

Run from the project root:  .venv/bin/python scripts/ch08_break_it.py
Writes reports/ch08/break_it.json. Uses the real Azure deployment in .env (values never printed).

1. multi_server   McpHub connects our server + the official third-party filesystem server.
2. agent_both     Real agent task that needs tools from both servers.
3. a_definitions  Input tokens consumed by tool definitions before the user types anything.
4. b_long_task    A ~30-step task, then the model must restate the original instruction.
5. c_restart      A brand-new process asks about "yesterday": MCP gives tools, not memory.
"""

import asyncio
import copy
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

from desk.agent_budget import AgentBudget  # noqa: E402
from desk.llm import build_client  # noqa: E402
from desk.mcp_agent import PROMPT, run_agent_mcp  # noqa: E402
from desk.mcp_client import McpHub  # noqa: E402

OUT = Path("reports/ch08/break_it.json")


def usage_only_call(client, model, tools):
    """One real call with a fixed 1-line user message; tool_choice none so only definitions vary."""
    kwargs = dict(model=model, store=False, instructions=PROMPT, max_output_tokens=16,
                  input=[{"role": "user", "content": "Reply with the single word OK."}])
    if tools:
        kwargs.update(tools=tools, tool_choice="none")
    started = time.monotonic()
    response = client.responses.create(**kwargs)
    return dict(tool_count=len(tools), definition_bytes=len(json.dumps(tools)),
                input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
                latency_seconds=round(time.monotonic() - started, 3))


def trace_steps(trace_path):
    rows = [json.loads(line) for line in Path(trace_path).read_text(encoding="utf-8").splitlines()]
    return [dict(step=r["step"], input_tokens=r["metrics"].get("input_tokens"),
                 output_tokens=r["metrics"].get("output_tokens"))
            for r in rows if r.get("event") == "model"]


async def live():
    load_dotenv()
    model = os.environ["AZURE_OPENAI_MODEL"]
    client = build_client("azure", 60)
    report = {"model": model, "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}

    async with McpHub() as hub:
        # 1. two servers, one of them third-party and unmodified
        by_server = {}
        for qualified, (server, _) in hub.tools.items():
            by_server.setdefault(server, []).append(qualified.split("__", 1)[1])
        fs_err, fs_text = await hub.call("filesystem__list_directory", {"path": str(Path("reports").resolve())})
        op_err, op_text = await hub.call("meridian-ops__get_order", {"order_id": "MS-10422"})
        report["multi_server"] = dict(servers=sorted(hub.sessions), failed=hub.failed,
                                      tool_counts={k: len(v) for k, v in by_server.items()},
                                      filesystem_list_directory=dict(is_error=fs_err, text=fs_text[:600]),
                                      ops_get_order=dict(is_error=op_err, text=op_text[:400]))
        print("multi_server", report["multi_server"]["tool_counts"], hub.failed, flush=True)

        # 2. real agent run that needs both servers
        both = await run_agent_mcp(
            "List the folders inside the reports directory, then tell me the status of order MS-10422. "
            "Answer in two short bullet points.", hub, client=client, model=model)
        report["agent_both"] = dict(stop_reason=both["stop_reason"], answer=both["answer"],
                                    tools_used=[c["tool"] for c in both["completed"]],
                                    budget=both["budget"], trace=both["trace"])
        print("agent_both", both["stop_reason"], report["agent_both"]["tools_used"], flush=True)

        # 3a. definition tax
        ops = [d for d in hub.definitions() if d["name"].startswith("meridian-ops__")]
        all_defs = hub.definitions()
        replicated = list(all_defs)
        copy_no = 0
        while len(replicated) < 50:  # LOWER BOUND: copies of real definitions, renamed to stay unique
            copy_no += 1
            for d in all_defs:
                c = copy.deepcopy(d)
                c["name"] = f"copy{copy_no}_{d['name']}"[:64]
                replicated.append(c)
        rows = [usage_only_call(client, model, [])]
        rows += [usage_only_call(client, model, ops), usage_only_call(client, model, all_defs),
                 usage_only_call(client, model, replicated)]
        base = rows[0]["input_tokens"]
        for r in rows:
            r["definition_tokens"] = r["input_tokens"] - base
        report["a_definitions"] = dict(rows=rows, note="50+ row replicates real definitions under new names; "
                                       "real distinct servers usually have longer descriptions, so it is a lower bound.")
        print("a_definitions", [(r["tool_count"], r["input_tokens"]) for r in rows], flush=True)

        # 3b. long task: one lookup per turn on purpose, then restate the instruction
        with sqlite3.connect("data/orders.db") as db:
            ids = [r[0] for r in db.execute("SELECT id FROM orders ORDER BY id LIMIT 28")]
        instruction = ("Look up each of these orders with get_order, strictly ONE tool call per turn, never in "
                       "parallel, in this order: " + ", ".join(ids) + ". When all are done, first restate my "
                       "original instruction word for word under the heading ORIGINAL, then give a table "
                       "of order id and status.")
        # First live run showed the prompt rule loses to the API flag: with parallel_tool_calls=True the
        # model batched all 28 calls into 1 turn. So we measure both: batched, and forced one-per-turn.
        for key, parallel in (("b_long_task_parallel", True), ("b_long_task", False)):
            long = await run_agent_mcp(instruction, hub, client=client, model=model,
                                       parallel_tool_calls=parallel,
                                       budget=AgentBudget(max_steps=40, max_tokens=400_000, max_seconds=900,
                                                          max_tool_calls=80))
            steps = trace_steps(long["trace"])
            answer = long["answer"] or ""
            report[key] = dict(parallel_tool_calls=parallel, order_count=len(ids),
                               stop_reason=long["stop_reason"], budget=long["budget"], per_step=steps,
                               first_step_input_tokens=steps[0]["input_tokens"] if steps else None,
                               last_step_input_tokens=steps[-1]["input_tokens"] if steps else None,
                               instruction_restated_exactly=instruction in answer,
                               all_ids_in_answer=all(i in answer for i in ids),
                               answer=answer[:4000], trace=long["trace"])
            print(key, long["stop_reason"], long["budget"]["steps"], long["budget"]["tokens"], flush=True)

    # 3c. restart amnesia: a new OS process, same servers, no memory
    proc = subprocess.run([sys.executable, "-m", "desk.mcp_agent",
                           "What did this customer say to us yesterday?"],
                          capture_output=True, text=True, timeout=300)
    try:
        c = json.loads(proc.stdout)
        report["c_restart"] = dict(new_process=True, exit_code=proc.returncode, stop_reason=c["stop_reason"],
                                   answer=c["answer"], tools_used=[x["tool"] for x in c["completed"]],
                                   budget=c["budget"])
    except (json.JSONDecodeError, KeyError):
        report["c_restart"] = dict(new_process=True, exit_code=proc.returncode, parse_error=True,
                                   stdout_tail=proc.stdout[-800:])
    print("c_restart", report["c_restart"].get("stop_reason"), flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    asyncio.run(live())
