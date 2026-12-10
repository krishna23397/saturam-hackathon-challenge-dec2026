"""Manifest check: every block folder has block.py with a `run` function, test_block.py and a complete
manifest.yaml that someone could choose the block from without reading the code (handbook section 4).

Usage: python -m contract.checks.manifest_check blocks
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Any

import yaml

from contract.checks.contract_check import block_dirs

REQUIRED: dict[str, type | tuple[type, ...]] = {
    "name": str,
    "version": str,
    "summary": str,
    "use_when": list,
    "not_when": list,
    "inputs": dict,
    "outputs": dict,
    "settings": dict,
    "reads": list,
    "writes": list,
    "needs_approval": bool,
    "dry_run": str,
    "model_use": dict,
    "failure_mode": str,
}
MODEL_USE_KEYS = ("uses_model", "purpose", "expected_cost")
SETTING_KEYS = ("type", "default", "description")
MIN_SUMMARY_WORDS = 6


def _has_run(block_py: Path) -> bool:
    tree = ast.parse(block_py.read_text(encoding="utf-8"))
    return any(isinstance(n, ast.FunctionDef) and n.name == "run" for n in tree.body)


def check_manifest(data: Any, folder: str) -> list[str]:
    if not isinstance(data, dict):
        return ["manifest is not a mapping"]
    problems: list[str] = []
    for key, kind in REQUIRED.items():
        if key not in data:
            problems.append(f"missing key: {key}")
        elif not isinstance(data[key], kind):
            problems.append(f"{key} must be {getattr(kind, '__name__', kind)}")
    if problems:
        return problems
    if data["name"] != folder:
        problems.append(f"name {data['name']!r} must equal folder {folder!r}")
    if len(str(data["summary"]).split()) < MIN_SUMMARY_WORDS:
        problems.append("summary is too short to choose the block from")
    for key in ("use_when", "not_when"):
        if not data[key] or not all(isinstance(x, str) and x.strip() for x in data[key]):
            problems.append(f"{key} needs at least one non-empty sentence")
    for name, spec in data["settings"].items():
        if not isinstance(spec, dict) or any(k not in spec for k in SETTING_KEYS):
            problems.append(f"setting {name} needs {', '.join(SETTING_KEYS)}")
    if any(k not in data["model_use"] for k in MODEL_USE_KEYS):
        problems.append(f"model_use needs {', '.join(MODEL_USE_KEYS)}")
    return problems


def check_block(block: Path) -> list[str]:
    problems: list[str] = []
    block_py, test_py, manifest = block / "block.py", block / "test_block.py", block / "manifest.yaml"
    if not block_py.is_file():
        problems.append("missing block.py")
    elif not _has_run(block_py):
        problems.append("block.py has no top-level run() function")
    if not test_py.is_file():
        problems.append("missing test_block.py")
    if not manifest.is_file():
        problems.append("missing manifest.yaml")
    else:
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            problems.append(f"manifest.yaml is not valid YAML: {exc}")
        else:
            problems += check_manifest(data, block.name)
    return [f"{block.name}: {p}" for p in problems]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0] if args else "blocks")
    blocks = block_dirs(root)
    problems = [p for b in blocks for p in check_block(b)]
    for p in problems:
        print(p)
    print(f"manifest check: {len(blocks)} block(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
