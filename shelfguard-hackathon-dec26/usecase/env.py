"""Runner-side settings from `.env` files (never read by blocks, never printed).

Search order: `shelfguard-hackathon-dec26/.env`, then the parent folder's `.env`. Real environment
variables always win, and an empty MODEL_PROVIDER in the environment forces offline (the tests do this).
Provider: `--provider` on the command line, else MODEL_PROVIDER, else the Desk project's LLM_PROVIDER.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILES = (ROOT / ".env", ROOT.parent / ".env")


def _parse(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def load_env(files: tuple[Path, ...] = ENV_FILES, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    merged: dict[str, str] = {}
    for path in reversed(files):  # nearer files override farther ones
        merged.update(_parse(path))
    merged.update(dict(os.environ if environ is None else environ))
    return merged


def resolve_provider(cli: str | None, env: Mapping[str, str]) -> str | None:
    """None or "" means offline."""
    if cli is not None:
        return cli.strip() or None
    if "MODEL_PROVIDER" in env:
        return env["MODEL_PROVIDER"].strip() or None
    return (env.get("LLM_PROVIDER") or "").strip() or None
