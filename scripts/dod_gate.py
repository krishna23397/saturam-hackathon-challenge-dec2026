"""Definition-of-done gate for a challenge. Plain code, no model calls.

    python scripts/dod_gate.py CH09     -> prints each check, exit 0 if all pass, 1 otherwise
    python scripts/dod_gate.py --hook   -> used by the Kiro PreToolUse hook (.kiro/hooks/dod-gate-before-commit.json):
                                           reads the tool call as JSON on stdin; if it is a git commit, runs the
                                           gate for the challenge named in the commit message; exit 2 blocks it.

The checks are the product rules in .kiro/steering/product.md ("Definition of done for a challenge").
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / ".kiro/specs/ch08-ch15/tasks.md"
FORBIDDEN = re.compile(r"^(bursar/|bursar_submission|06-grant-disbursements/|memory/|outbox/|\.env|.*node_modules/)")


def section(text, ch):
    match = re.search(rf"^## {ch}\b.*?(?=^## |\Z)", text, re.S | re.M)
    return match.group(0) if match else ""


def _has_breakit(notes: str, ch: str) -> bool:
    """True if any '## CHnn ...' section of NOTES.md contains a '### Break-it' heading."""
    for match in re.finditer(rf"^## {ch}\b.*?(?=^## |\Z)", notes, re.S | re.M):
        if re.search(r"^### Break-it", match.group(0), re.M | re.I):
            return True
    return False


def checks(ch: str):
    ch = ch.upper()
    tasks = section(TASKS.read_text(encoding="utf-8"), ch)
    open_tasks = [line.strip() for line in tasks.splitlines() if line.strip().startswith("- [ ]")]
    notes = (ROOT / "NOTES.md").read_text(encoding="utf-8")
    staged = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=ROOT, capture_output=True,
                            text=True).stdout.split()
    results = [
        ("spec section exists in tasks.md", bool(tasks), ""),
        ("every spec task is ticked", bool(tasks) and not open_tasks, "; ".join(open_tasks)[:400]),
        *[(f"docs/{kind}/{ch}.md written", (ROOT / f"docs/{kind}/{ch}.md").is_file()
           and (ROOT / f"docs/{kind}/{ch}.md").stat().st_size > 500, "")
          for kind in ("challenges", "decisions", "learning")],
        ("results recorded in NOTES.md", f"## {ch}" in notes, ""),
        # Brief ground rule 4 + product rule 4. Tightened after CH09 passed the gate without its Break-it runs.
        ("Break-it section under this challenge in NOTES.md", _has_breakit(notes, ch), "add '### Break-it' with results"),
        ("SCORECARD.md has a section", f"## {ch}" in (ROOT / "SCORECARD.md").read_text(encoding="utf-8"), ""),
        ("PRODUCT.md has a product-owner section", f"## {ch}" in (ROOT / "PRODUCT.md").read_text(encoding="utf-8"), ""),
        ("no forbidden files staged (bursar, .env, memory, outbox, node_modules)",
         not [f for f in staged if FORBIDDEN.match(f)], ", ".join(f for f in staged if FORBIDDEN.match(f))),
    ]
    return results


def report(ch):
    results = checks(ch)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    return all(ok for _, ok, _ in results)


def commit_challenge(tool_input: dict):
    """Return 'CHnn' if this tool call makes a git commit, else None."""
    command = str(tool_input.get("command", ""))
    text = command
    for script in re.findall(r"(/tmp/[\w./-]+\.sh)", command):  # our commits run from small /tmp scripts
        try:
            text += "\n" + Path(script).read_text(encoding="utf-8")
        except OSError:
            pass
    if "git commit" not in text:
        return None
    found = re.search(r"git commit[^\n]*?-m\s+[\"']?(CH\d{2})", text) or re.search(r"\b(CH\d{2}):", text)
    return found.group(1) if found else "UNKNOWN"


def hook():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0  # not a tool event we understand: never block on our own parsing problem
    ch = commit_challenge(event.get("tool_input") or {})
    if ch is None:
        return 0
    if ch == "UNKNOWN":
        print("Commit blocked: the commit message must start with 'CHnn:' so the definition-of-done gate can run.",
              file=sys.stderr)
        return 2
    failed = [(n, d) for n, ok, d in checks(ch) if not ok]
    if failed:
        print(f"Commit blocked by the {ch} definition-of-done gate:", file=sys.stderr)
        for name, detail in failed:
            print(f"  FAIL {name}" + (f" ({detail})" if detail else ""), file=sys.stderr)
        return 2
    print(f"{ch} definition-of-done gate passed.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--hook"]:
        sys.exit(hook())
    if len(sys.argv) != 2 or not re.fullmatch(r"(?i)ch\d{2}", sys.argv[1]):
        sys.exit("usage: dod_gate.py CHnn | --hook")
    sys.exit(0 if report(sys.argv[1]) else 1)
