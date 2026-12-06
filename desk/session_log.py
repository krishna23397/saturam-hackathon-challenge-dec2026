"""CH10: every agent event appended to a JSONL session log (fsync per line), so `--resume <id>` can continue a killed run.

Event kinds written by the agent loop:
  start        question, settings
  model_output the model's items for one step (written BEFORE any tool runs)
  tool_result  one tool's output (written right AFTER it runs: the resume never repeats a finished side effect)
  step         the completed step (items + digests + loaded tools + budget counters)
  final        the answer
CH09 Break-it: a kill at step 25 kept the trace but lost the run. This log is the run's memory.
"""

import json
import os
from pathlib import Path

from desk.sessions import session_path  # CH02 name rules, reused

ROOT = Path(os.getenv("DESK_SESSION_LOGS", "sessions/agent"))


class SessionLog:
    def __init__(self, session_id, root=None):
        session_path(session_id)  # validates the id (safe characters only)
        self.session_id = session_id
        self.path = Path(root or ROOT) / f"{session_id}.jsonl"

    def append(self, kind, **data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"kind": kind, **data}, ensure_ascii=False) + "\n")
            file.flush()
            os.fsync(file.fileno())

    def events(self):
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                break  # a torn last line from a kill: everything before it is valid
        return rows

    def state(self):
        """What a resume needs: the question, completed steps, a pending (half-run) step, and the final answer."""
        events = self.events()
        start = next((e for e in events if e["kind"] == "start"), None)
        steps = [e for e in events if e["kind"] == "step"]
        final = next((e for e in events if e["kind"] == "final"), None)
        pending, results = None, {}
        last_step_at = max((i for i, e in enumerate(events) if e["kind"] == "step"), default=-1)
        for event in events[last_step_at + 1:]:
            if event["kind"] == "model_output":
                pending, results = event, {}
            elif event["kind"] == "tool_result" and pending is not None:
                results[event["call_id"]] = event
        return dict(start=start, steps=steps, pending=pending, pending_results=results, final=final)
