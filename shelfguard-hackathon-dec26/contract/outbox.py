"""Outbox handed to blocks. Actions never leave the machine (handbook section 8).

Dry run plans writes but performs none. Live writes are idempotent: the same name with the same content
is a no-op, the same name with different content is refused.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class OutboxConflict(RuntimeError):
    """A different payload already exists under the same name."""


class Outbox:
    def __init__(self, root: str | Path, dry_run: bool = True) -> None:
        self._root = Path(root)
        self.dry_run = dry_run
        self.planned: list[str] = []

    @staticmethod
    def _check(part: str) -> str:
        if not _SAFE.match(part) or ".." in part:
            raise ValueError(f"unsafe outbox name: {part!r}")
        return part

    def target(self, kind: str, name: str) -> str:
        return f"{self._check(kind)}/{self._check(name)}.json"

    def write(self, kind: str, name: str, payload: Mapping[str, Any]) -> Path | None:
        """Write one item. Returns the path, or None in dry run (the write is only planned)."""
        target = self.target(kind, name)
        text = json.dumps(dict(payload), sort_keys=True, indent=2, default=str) + "\n"
        if self.dry_run:
            self.planned.append(target)
            return None
        path = self._root / target
        if path.exists():
            if path.read_text(encoding="utf-8") == text:
                return path
            raise OutboxConflict(f"different payload already filed: {target}")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        return path

    def written(self) -> list[str]:
        if not self._root.is_dir():
            return []
        return sorted(str(p.relative_to(self._root)) for p in self._root.rglob("*.json"))
