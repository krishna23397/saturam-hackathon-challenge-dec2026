"""Kiro hook actions for ShelfGuard (phase 9). Run inside WSL from the ShelfGuard folder.

  block-test       PostFileSave on blocks/<name>/*.py: that block's tests + contract and manifest checks
  schema-check     PostFileSave on usecase/config/*.yaml, blocks/*/manifest.yaml, data/SCHEMA.md:
                   schema, lexicon, data-rules conformance and manifest checks
  guard            PreToolUse on file-writing tools: asks before the agent edits protected files
                   (starter contract, business rules, answer keys, financial limits)
  prompt           UserPromptSubmit: runs a manual check only when the prompt contains a keyword:
                   "sg:regression" (make check + slow tests), "sg:eval-audit" (offline eval + isolation),
                   "sg:security" (secret scan + contract and isolation tests)
  regression | eval-audit | security   the same manual checks, for a terminal (`make hook-...`)

Every action is offline (MODEL_PROVIDER forced empty: no paid model calls), read-only for the code
(no formatting, no fixes), and never commits or pushes. The hook payload on stdin is untrusted JSON:
it is only searched for a file path or prompt text, never executed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "bin" / "python")
OFFLINE = {**os.environ, "MODEL_PROVIDER": ""}
KEYWORDS = {"sg:regression": "regression", "sg:eval-audit": "eval-audit", "sg:security": "security"}
PROTECTED = (
    (re.compile(r"(^|/)contract/"), "starter contract (contract/ is frozen; tech.md)"),
    (re.compile(r"(^|/)\.kiro/steering/business-rules\.md$"), "binding business rules"),
    (re.compile(r"(^|/)_key/"), "answer key"),
    (re.compile(r"(^|/)meta\.json$"), "run parameters incl. auto_file_limit_inr"),
    (re.compile(r"(^|/)tests/golden_rules\.json$"), "golden business-rule cases"),
    (re.compile(r"(^|/)data/oracle\.py$"), "business-rule oracle"),
)
LIMIT_TEXT = re.compile(r"auto_file_limit_inr|200000|2,00,000")


def payload() -> Any:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    text = sys.stdin.read()
    try:
        return json.loads(text) if text.strip() else {}
    except ValueError:
        return {"_text": text}


def strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def to_posix(path: str) -> str:
    """Windows/UNC paths from the IDE (\\\\wsl.localhost\\Ubuntu\\home\\...) to the WSL path."""
    p = path.replace("\\", "/")
    p = re.sub(r"^//wsl(\.localhost|\$)/[^/]+", "", p)
    return p


def rel(path: str) -> str | None:
    """Path relative to the ShelfGuard folder, or None when the path is elsewhere."""
    p = to_posix(path)
    marker = "shelfguard-hackathon-dec26/"
    if marker in p:
        return p.split(marker, 1)[1]
    candidate = Path(p)
    try:
        return str(candidate.resolve().relative_to(ROOT)) if candidate.is_absolute() else None
    except ValueError:
        return None


def run(cmd: list[str], title: str) -> int:
    print(f"$ {' '.join(cmd)}  # {title}", flush=True)
    done = subprocess.run(cmd, cwd=ROOT, env=OFFLINE, capture_output=True, text=True)
    tail = (done.stdout + done.stderr).strip().splitlines()[-25:]
    print("\n".join(tail))
    print(f"-> {'ok' if done.returncode == 0 else f'FAILED (exit {done.returncode})'}\n", flush=True)
    return done.returncode


def block_test(data: Any) -> int:
    blocks = sorted(
        {
            m.group(1)
            for s in strings(data)
            if (r := rel(s))
            for m in [re.match(r"blocks/([a-z0-9_]+)/[^/]+\.py$", r)]
            if m
        }
    )
    if not blocks:
        print("block-test: no block file in the hook payload; nothing to do")
        return 0
    rc = 0
    for name in blocks:
        test = ROOT / "blocks" / name / "test_block.py"
        if test.is_file():
            rc |= run([PY, "-m", "pytest", "-q", "-x", str(test.relative_to(ROOT))], f"{name} block tests")
    rc |= run([PY, "-m", "contract.checks.contract_check", "blocks"], "contract check")
    rc |= run([PY, "-m", "contract.checks.manifest_check", "blocks"], "manifest check")
    return 0 if rc == 0 else 1  # report, never block a save


def schema_check(data: Any) -> int:
    touched = [r for s in strings(data) if (r := rel(s))]
    relevant = [
        r
        for r in touched
        if r.startswith("usecase/config/") or r.endswith("manifest.yaml") or r == "data/SCHEMA.md"
    ]
    if not relevant:
        print("schema-check: no schema, config or manifest file in the hook payload; nothing to do")
        return 0
    tests = [
        "tests/test_statement3_schema.py",
        "tests/test_notes_lexicon.py",
        "tests/test_data_rules_conformance.py",
        "tests/test_contract_checks.py",
    ]
    rc = run([PY, "-m", "pytest", "-q", *[t for t in tests if (ROOT / t).is_file()]], "schema compatibility")
    rc |= run([PY, "-m", "contract.checks.manifest_check", "blocks"], "manifest check")
    return 0 if rc == 0 else 1


def guard(data: Any) -> int:
    """PreToolUse: ask the user before the agent writes a protected file (never blocks silently)."""
    reasons = []
    texts = strings(data)
    for s in texts:
        r = rel(s)
        if r is None:
            continue
        for pattern, what in PROTECTED:
            if pattern.search(r):
                reasons.append(f"{r}: {what}")
        if r.startswith("usecase/config/") and any(LIMIT_TEXT.search(t) for t in texts):
            reasons.append(f"{r}: looks like a financial-limit change")
    if reasons:
        decision = {
            "hookSpecificOutput": {
                "permissionDecision": "ask",
                "permissionDecisionReason": "Protected ShelfGuard file; needs your approval: "
                + "; ".join(sorted(set(reasons))),
            }
        }
        print(json.dumps(decision))
    return 0


def regression() -> int:
    rc = run(["make", "check"], "full check: format, lint, types, contract, manifest, tests")
    rc |= run(["make", "check-slow"], "statement-scale slow tests")
    return rc


def eval_audit() -> int:
    data_dir = os.environ.get("DATA_DIR", "data/out/seed1")
    out = "/tmp/shelfguard_hook_eval"
    rc = run(
        [
            PY,
            "-m",
            "pytest",
            "-q",
            "tests/test_research_evaluation.py",
            "-k",
            "answer_key or never_opens or blind or human",
        ],
        "answer-key isolation and label guards",
    )
    if (ROOT / data_dir).is_dir():
        Path(out).mkdir(parents=True, exist_ok=True)
        rc |= run(
            [
                PY,
                "-m",
                "research.eval",
                data_dir,
                "--provider",
                "",
                "--out",
                f"{out}/results.json",
                "--scorecard",
                f"{out}/scorecard.md",
            ],
            f"offline eval on {data_dir} (dry run, temp output)",
        )
    else:
        print(f"eval-audit: {data_dir} not found; run `make data SEED=1` first")
    return rc


def security() -> int:
    rc = 0
    secret = re.compile(
        r"(api[_-]?key|secret|password|token)\s*[=:]\s*['\"]?[A-Za-z0-9/+_\-]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}",
        re.I,
    )
    # Values explicitly marked as fakes (used by tests to prove a key is never printed) are not secrets.
    fake = re.compile(r"sk-test-|NEVER-PRINT|example\.invalid|fake|dummy", re.I)
    listed = [
        n
        for n in subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "-z", "."],
            cwd=ROOT,
            capture_output=True,
            text=True,
        ).stdout.split("\0")
        if n
    ]  # -z: file names with spaces stay whole
    hits = []
    for name in listed:
        path = ROOT / name
        if path.suffix in (".pdf", ".png", ".jpg", ".zip") or not path.is_file() or name == ".env.example":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if any(not fake.search(m.group(0)) for m in secret.finditer(text)):
            hits.append(name)
    env_files = [n for n in listed if re.search(r"(^|/)\.env(\.|$)", n) and not n.endswith(".env.example")]
    print(
        f"secret scan: {len(listed)} files, {len(hits)} possible secrets {hits}; "
        f".env files visible to git: {env_files}"
    )
    rc |= 1 if hits or env_files else 0
    rc |= run(
        [PY, "-m", "contract.checks.contract_check", "blocks"], "blocks: no env, network or provider SDK"
    )
    rc |= run(
        [
            PY,
            "-m",
            "pytest",
            "-q",
            "tests/test_research_evaluation.py",
            "tests/test_contract_checks.py",
            "tests/test_enterprise_intelligence.py",
            "-k",
            "answer_key or never_opens or contract or inner_html or security or imports",
        ],
        "isolation, contract and UI safety tests",
    )
    rc |= run(
        [
            PY,
            "-m",
            "pytest",
            "-q",
            "blocks/investigate_evidence/test_block.py",
            "-k",
            "untrusted or denied or money",
        ],
        "prompt-injection and permission tests (fake model)",
    )
    return rc


def prompt(data: Any) -> int:
    text = " ".join(strings(data)).lower()
    for word, action in KEYWORDS.items():
        if word in text:
            print(f"[ShelfGuard hook: {word}]")
            return {"regression": regression, "eval-audit": eval_audit, "security": security}[action]() and 0
    return 0  # no keyword: do nothing, add nothing to the prompt


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    action = argv[0]
    if action in ("block-test", "schema-check", "guard", "prompt"):
        data = payload()
        return {"block-test": block_test, "schema-check": schema_check, "guard": guard, "prompt": prompt}[
            action
        ](data)
    if action in ("regression", "eval-audit", "security"):
        return {"regression": regression, "eval-audit": eval_audit, "security": security}[action]()
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
