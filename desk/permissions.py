"""CH10: permissions. A policy per tool (allow, ask, deny) with rules on arguments, and three modes.

Decided by code, never by the model. CH08 showed a prompt rule losing to an API flag; CH09 Break-it showed the agent
searching for delete tools on its own. So every tool call passes this gate before it runs.

    mode read-only    : any MCP write tool is denied
    mode ask-on-write : write tools without a rule need approval
    mode auto         : write tools without a rule are allowed (rules still apply)
Read-only tools (MCP annotation readOnlyHint) are always allowed unless a rule says otherwise.
"""

import fnmatch
import json
import sys
from dataclasses import dataclass
from pathlib import Path

DECISIONS = ("allow", "ask", "deny")
MODES = ("read-only", "ask-on-write", "auto")
OPS = {"gt": lambda a, b: a > b, "gte": lambda a, b: a >= b, "lt": lambda a, b: a < b,
       "lte": lambda a, b: a <= b}


@dataclass
class Decision:
    decision: str
    reason: str
    approver: str | None = None
    rule: int | None = None  # index of the rule that matched; None = mode default


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _matches(when, args) -> bool:
    for field, condition in (when or {}).items():
        value = args.get(field)
        for op, limit in condition.items():
            if op == "eq":
                if value != limit:
                    return False
            elif op == "in":
                if value not in limit:
                    return False
            elif op in OPS:
                number = _number(value)
                # Fail closed: a missing or non-numeric amount can't slip past a limit ("7,500" or "lots").
                if number is not None and not OPS[op](number, limit):
                    return False
            else:
                raise ValueError(f"Unknown condition operator: {op}")
    return True


class Policy:
    def __init__(self, rules, mode="ask-on-write"):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        for rule in rules:
            if rule.get("decision") not in DECISIONS:
                raise ValueError(f"bad decision in rule {rule}")
        self.rules, self.mode = rules, mode

    @classmethod
    def from_file(cls, path="config/permissions.json", mode=None):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["rules"], mode or data.get("mode", "ask-on-write"))

    def decide(self, tool: str, args: dict, read_only: bool, is_mcp: bool = True) -> Decision:
        if self.mode == "read-only" and is_mcp and not read_only:
            return Decision("deny", "Read-only mode: write tools are disabled.")
        for index, rule in enumerate(self.rules):
            if fnmatch.fnmatchcase(tool, rule["tool"]) and _matches(rule.get("when"), args):
                return Decision(rule["decision"], rule.get("reason", ""), rule.get("approver"), index)
        if read_only:
            return Decision("allow", "Read-only tool.")
        default = {"read-only": "deny", "ask-on-write": "ask", "auto": "allow"}[self.mode]
        return Decision(default, f"Write tool with no specific rule ({self.mode} mode).")


class TerminalApprover:
    """The CH10 'ask': a prompt that blocks the terminal. With no human at a terminal it can only say 'pending'.
    The brief's Break-it is about exactly this limit: a manager who answers tomorrow has nowhere to answer."""

    def __init__(self, stream_in=None, stream_out=None):
        self.stream_in, self.stream_out = stream_in or sys.stdin, stream_out or sys.stderr

    def __call__(self, tool, args, decision: Decision) -> str:
        if not getattr(self.stream_in, "isatty", lambda: False)():
            return "pending"
        self.stream_out.write(f"\nAPPROVAL NEEDED ({decision.approver or 'approver'}): {tool} {json.dumps(args)}\n"
                              f"Reason: {decision.reason}\nApprove? [y/N] ")
        self.stream_out.flush()
        answer = self.stream_in.readline().strip().lower()  # blocks until someone types
        return "approved" if answer in ("y", "yes") else "rejected"


class ScriptedApprover:
    """For tests and experiments: answers in order, then 'pending'."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, tool, args, decision):
        self.asked.append((tool, args, decision.reason))
        return self.answers.pop(0) if self.answers else "pending"
