"""CH10: the harness, the runtime layer around the model. Plain code; it adds no model calls of its own.

    permissions  every tool call is checked (allow / ask / deny + argument rules + mode) BEFORE it runs
    hooks        pre-tool, post-tool and on-stop callbacks that can log, modify or block
                 (built in: permission gate, audit log, verify-before-finish)
    sandbox      `run_python` / `run_skill_script` run only inside desk.sandbox (no network, one work folder)
    skills       folders in skills/; only one-liners in context; `load_skill` brings the body in
    AGENTS.md    project rules loaded at start
    sessions     every event appended to a JSONL log; `--resume <id>` continues a killed run
The agent loop (desk/context_agent.py) calls these hook points; without a harness it behaves exactly as in CH09.
"""

import json
import re
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from desk import skills as skill_store
from desk.business_tools import connect_readonly
from desk.permissions import Policy, TerminalApprover
from desk.sandbox import Sandbox
from desk.session_log import SessionLog

ORDER_ID = re.compile(r"\bMS-\d{5}\b")
# Harness-local tools that only read. Everything else local is a write and needs a rule (see config/permissions.json).
LOCAL_READ_ONLY = {"search_tools", "read_result", "recall_customer", "load_skill"}
SANDBOX_INPUTS = {"catalog.csv": ("data/catalog.csv", "catalog.csv"),
                  "orders.db": ("data/orders.db", "orders_snapshot.db")}
# Live finding (d4): with the whole order DB open to run_python, the model wrote its own SQL instead of using the
# skill, and rebuilt the report after the skill was deleted. So data access is part of the capability: the order
# DB snapshot goes only to skill scripts that declare `needs: orders.db`; ad-hoc code gets the catalogue only.
RUN_PYTHON_INPUTS = ("catalog.csv",)


def _fn(name, description, properties, required):
    return {"type": "function", "name": name, "description": description, "strict": False,
            "parameters": {"type": "object", "properties": properties, "required": required,
                           "additionalProperties": False}}


TOOLS = [
    _fn("load_skill", "Read the full instructions of an installed skill (see the Skills list) before using it.",
        {"name": {"type": "string"}}, ["name"]),
    _fn("run_skill_script", "Run a script that belongs to an installed skill, inside the sandbox.",
        {"skill": {"type": "string"}, "script": {"type": "string"},
         "args": {"type": "array", "items": {"type": "string"}, "maxItems": 10}}, ["skill", "script"]),
    _fn("run_python", "Run Python (standard library only) inside the sandbox: no network, no access to user files. "
        "Only the work folder is visible. Ask for data files with inputs (allowed: catalog.csv). Order data is "
        "not available here; use the order tools or an installed skill. Print the results you need.",
        {"code": {"type": "string", "maxLength": 20000},
         "inputs": {"type": "array", "items": {"type": "string", "enum": list(RUN_PYTHON_INPUTS)}}}, ["code"]),
]
TOOL_NAMES = {t["name"] for t in TOOLS}


class PermissionHook:
    def __init__(self):
        self.approved = {}  # (tool, args) -> approver, for calls a human approved in this process

    @staticmethod
    def _key(name, args):
        return name, json.dumps(args, sort_keys=True)

    def pre_tool(self, h, call):
        name, args = call["name"], call["args"]
        read_only = name in LOCAL_READ_ONLY or h.is_read_only(name)
        decision = h.policy.decide(name, args, read_only=read_only, is_mcp="__" in name)
        record = dict(tool=name, args=args, decision=decision.decision, reason=decision.reason,
                      approver=decision.approver, rule=decision.rule)
        if decision.decision == "ask":
            # Logged BEFORE waiting. Found live (b1): the run froze at the terminal prompt and the log showed no
            # trace of a waiting approval, because the decision was only written after the answer.
            h.event("approval_requested", tool=name, args=args, reason=decision.reason, approver=decision.approver)
            record["answer"] = h.approver(name, args, decision)
        h.decisions.append(record)
        h.event("permission", **record)
        if decision.decision == "deny":
            return {"block": f"PERMISSION_DENIED: {decision.reason} The action was NOT run."}
        if decision.decision == "ask" and record["answer"] == "rejected":
            return {"block": f"PERMISSION_REJECTED: the {decision.approver or 'approver'} said no. Not run."}
        if decision.decision == "ask" and record["answer"] == "approved":
            self.approved[self._key(name, args)] = decision.approver or "approver"
        if decision.decision == "ask" and record["answer"] != "approved":
            return {"block": f"APPROVAL_PENDING: {decision.reason} Nobody has approved it, so it was NOT run. "
                             "Tell the user it is waiting for approval."}
        return None


    def post_tool(self, h, call, result):
        # Found live (b1t): after an approved refund the model said it "couldn't verify the request reached a
        # manager". The result now says who approved it, so the model (and the audit) can see it.
        approver = self.approved.pop(self._key(call["name"], call["args"]), None)
        if approver and not result["is_error"]:
            return {"text": f"APPROVED by {approver}, then run. Result: {result['text']}"}
        return None


class AuditHook:
    def __init__(self, path):
        self.path = Path(path)

    def post_tool(self, h, call, result):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = dict(at=datetime.now(timezone.utc).isoformat(), session=h.log.session_id, tool=call["name"],
                     args=call["args"], is_error=result["is_error"], result_chars=len(result["text"]),
                     blocked=result["text"].split(":")[0] if result["is_error"] else None)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")


class VerifyDraftsHook:
    """Verify-before-finish: every draft saved in this run must reference a real order ID (checked in the DB)."""

    def on_stop(self, h, answer):
        # Drafts come from the session log, not from memory, so drafts saved before a kill are checked after resume.
        drafts = [e["arguments"] for e in h.log.events()
                  if e["kind"] == "tool_result" and e["name"].endswith("draft_email") and not e["is_error"]]
        self.drafts = drafts
        problems = []
        for draft in drafts:
            text = f"{draft.get('subject', '')} {draft.get('body', '')}"
            ids = sorted(set(ORDER_ID.findall(text)))
            if not ids:
                problems.append(f"draft '{draft.get('subject', '')[:60]}' names no order ID")
                continue
            with closing(connect_readonly()) as conn:
                missing = [i for i in ids if conn.execute("SELECT 1 FROM orders WHERE id = ?", (i,)).fetchone() is None]
            if missing:
                problems.append(f"draft '{draft.get('subject', '')[:60]}' cites unknown order(s) {', '.join(missing)}")
        h.event("verify", drafts=len(drafts), problems=problems)
        if problems:
            return ("VERIFY_FAILED before finishing: " + "; ".join(problems) +
                    ". Fix the drafts (save a corrected draft) or explain why, then give the final answer.")
        return None


class Harness:
    def __init__(self, session_id, policy=None, approver=None, hooks=None, skills_root="skills", sandbox=None,
                 agents_md="config/AGENTS.md", log_root=None, audit_path=None, max_verify_rounds=2):
        self.log = SessionLog(session_id, log_root)
        self.policy = policy or Policy.from_file()
        self.approver = approver or TerminalApprover()
        self.sandbox = sandbox or Sandbox(work_dir=f"sandbox/{session_id}")
        self.skills_root, self.agents_md = skills_root, Path(agents_md)
        self.hooks = hooks if hooks is not None else [
            PermissionHook(), AuditHook(audit_path or self.log.path.with_suffix(".audit.jsonl")), VerifyDraftsHook()]
        self.decisions, self.max_verify_rounds = [], max_verify_rounds
        self.is_read_only = lambda name: False

    def bind(self, hub):
        self.is_read_only = hub.is_read_only

    def event(self, kind, **data):
        self.log.append(kind, **data)

    # -- context ---------------------------------------------------------------------------------------------
    def instructions(self, base):
        parts = [base]
        if self.agents_md.exists():
            parts.append("Project instructions (AGENTS.md; follow them):\n" + self.agents_md.read_text(encoding="utf-8"))
        listing = skill_store.one_liners(self.skills_root)
        if listing:
            parts.append(listing)
        return "\n\n".join(parts)

    def definitions(self):
        return TOOLS

    # -- hook points -----------------------------------------------------------------------------------------
    def pre_tool(self, name, args, call_id):
        call = dict(name=name, args=args, call_id=call_id)
        for hook in self.hooks:
            outcome = hook.pre_tool(self, call) if hasattr(hook, "pre_tool") else None
            if outcome and "block" in outcome:
                return outcome["block"], call["args"]
            if outcome and "args" in outcome:
                call["args"] = outcome["args"]
        return None, call["args"]

    def post_tool(self, name, args, is_error, text):
        call, result = dict(name=name, args=args), dict(is_error=is_error, text=text)
        for hook in self.hooks:
            outcome = hook.post_tool(self, call, result) if hasattr(hook, "post_tool") else None
            if outcome and "text" in outcome:
                result["text"] = outcome["text"]
        return result["text"]

    def on_stop(self, answer):
        for hook in self.hooks:
            feedback = hook.on_stop(self, answer) if hasattr(hook, "on_stop") else None
            if feedback:
                return feedback
        return None

    # -- harness tools ---------------------------------------------------------------------------------------
    def call(self, name, args):
        try:
            if name == "load_skill":
                return False, json.dumps(skill_store.load(self.skills_root, args.get("name", "")), ensure_ascii=False)
            if name == "run_skill_script":
                path = skill_store.script_path(self.skills_root, args.get("skill", ""), args.get("script", ""))
                for need in skill_store.discover(self.skills_root)[args["skill"]]["needs"]:
                    if need in SANDBOX_INPUTS:
                        self.sandbox.put(*SANDBOX_INPUTS[need])
                script = self.sandbox.put(path, f"skill_{args['skill']}_{path.name}")
                result = self.sandbox.run(script=script, args=args.get("args") or [])
                return result["exit_code"] != 0, json.dumps(result, ensure_ascii=False)
            if name == "run_python":
                for need in args.get("inputs") or []:
                    if need not in RUN_PYTHON_INPUTS:
                        return True, (f"INPUT_NOT_ALLOWED: run_python can use {list(RUN_PYTHON_INPUTS)} only. "
                                      "For order data use the order tools or an installed skill.")
                    self.sandbox.put(*SANDBOX_INPUTS[need])
                result = self.sandbox.run(code=str(args.get("code", "")))
                return result["exit_code"] != 0, json.dumps(result, ensure_ascii=False)
        except ValueError as error:
            return True, str(error)
        return True, f"UNKNOWN_HARNESS_TOOL: {name}"


def default_harness(session_id, mode=None, approver=None, **kwargs):
    return Harness(session_id, policy=Policy.from_file(mode=mode), approver=approver, **kwargs)
