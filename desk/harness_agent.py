"""CH10: run Desk inside the harness.

    python -m desk.harness_agent --session s1 "question"              start (session log: sessions/agent/s1.jsonl)
    python -m desk.harness_agent --resume s1                          continue a killed run from its session log
    python -m desk.harness_agent --mode read-only --session s2 "..."  permission mode: read-only | ask-on-write | auto
Tools come from config/mcp_servers_ch10.json (meridian-ops + meridian-actions). The agent loop is CH09's
(desk/context_agent.py); the harness adds the control layer around it.
"""

import argparse
import asyncio
import json
from pathlib import Path

from desk.agent_budget import AgentBudget
from desk.context_agent import run_agent_ctx
from desk.harness import default_harness
from desk.mcp_client import McpHub

CONFIG = "config/mcp_servers_ch10.json"


async def run(question, session_id, mode=None, approver=None, budget=None, client=None, model=None,
              parallel_tool_calls=True, trace_root="reports/ch10/runs", config=CONFIG, memory_dir=None,
              **harness_kwargs):
    harness = default_harness(session_id, mode=mode, approver=approver, **harness_kwargs)
    if question is None:  # resume: the question comes from the session log, never from the caller
        start = harness.log.state()["start"]
        if start is None:
            raise SystemExit(f"No session log to resume for '{session_id}'")
        question = start["question"]
    async with McpHub(config) as hub:
        return await run_agent_ctx(question, hub, session_id=session_id, budget=budget or AgentBudget(),
                                   client=client, model=model, trace_root=Path(trace_root),
                                   parallel_tool_calls=parallel_tool_calls, harness=harness,
                                   memory_dir=memory_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Desk CH10 agent inside the harness")
    parser.add_argument("--session")
    parser.add_argument("--resume", metavar="SESSION_ID")
    parser.add_argument("--mode", choices=["read-only", "ask-on-write", "auto"])
    parser.add_argument("--one-call-per-step", action="store_true")
    parser.add_argument("question", nargs="*")
    args = parser.parse_args(argv)
    session = args.resume or args.session
    if not session or (not args.resume and not args.question):
        parser.error("give --session ID and a question, or --resume ID")
    result = asyncio.run(run(None if args.resume else " ".join(args.question), session, mode=args.mode,
                             parallel_tool_calls=not args.one_call_per_step,
                             budget=AgentBudget(max_steps=60, max_tokens=600_000, max_seconds=1800, max_tool_calls=120)))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
