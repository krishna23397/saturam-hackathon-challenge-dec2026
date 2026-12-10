"""Data store handed to blocks. Reads DATA_DIR, holds run-scoped clean and KPI tables, refuses `_key/`.

Handbook section 5.1: the system must never read the answer key; the data store refuses to.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Literal

KEY_DIR = "_key"
ENCODING = "utf-8-sig"  # tolerates a UTF-8 byte-order mark (spec 02, D2-1)
Layer = Literal["raw", "clean", "kpi"]
LAYERS: tuple[str, ...] = ("raw", "clean", "kpi")
WRITE_ONCE: frozenset[str] = frozenset({"raw"})


class KeyAccessError(PermissionError):
    """Raised on any attempt to read the answer key folder."""


class LayerWriteError(RuntimeError):
    """Raised on a second write to a write-once (raw) table."""


class StorePathError(ValueError):
    """Raised for a path outside DATA_DIR or a malformed name."""


class DataStore:
    """DATA_DIR files are the immutable source.

    Raw (write-once), clean and KPI tables live only for the run.
    """

    def __init__(self, data_dir: str | Path) -> None:
        self._root = Path(data_dir).resolve()
        self._tables: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.access_log: list[str] = []

    @property
    def root(self) -> Path:
        return self._root

    def _resolve(self, *parts: str) -> Path:
        for part in parts:
            if not part or "\x00" in part:
                raise StorePathError(f"invalid path part: {part!r}")
        path = self._root.joinpath(*parts).resolve()
        if not path.is_relative_to(self._root):
            raise StorePathError(f"path outside data dir: {'/'.join(parts)}")
        rel = path.relative_to(self._root)
        if rel.parts and rel.parts[0].casefold() == KEY_DIR:
            raise KeyAccessError("the answer key is not readable by the system")
        return path

    # Raw layer -------------------------------------------------------------
    def has_table(self, name: str) -> bool:
        return self._resolve(f"{name}.csv").is_file()

    def read_table(self, name: str) -> list[dict[str, str]]:
        """Rows as strings, verbatim.

        Ragged rows: extra values sit under the key "" (joined by "|"); missing values are "".
        """
        path = self._resolve(f"{name}.csv")
        with path.open(encoding=ENCODING, newline="") as handle:
            reader = csv.DictReader(handle, restkey="", restval="")
            rows: list[dict[str, str]] = []
            for row in reader:
                extra = row.pop("", None)
                clean = {str(k): ("" if v is None else str(v)) for k, v in row.items()}
                if extra is not None:
                    clean[""] = "|".join(str(x) for x in extra) if isinstance(extra, list) else str(extra)
                rows.append(clean)
        self.access_log.append(f"{name}.csv")
        return rows

    def table_columns(self, name: str) -> list[str]:
        """Header of DATA_DIR/<name>.csv (works for tables with no data rows)."""
        path = self._resolve(f"{name}.csv")
        with path.open(encoding=ENCODING, newline="") as handle:
            header = next(csv.reader(handle), [])
        return [str(col) for col in header]

    def list_documents(self, folder: str) -> list[str]:
        directory = self._resolve(folder)
        if not directory.is_dir():
            return []
        return sorted(p.stem for p in directory.glob("*.md") if p.is_file())

    def read_document(self, folder: str, doc_id: str) -> str:
        text = self._resolve(folder, f"{doc_id}.md").read_text(encoding=ENCODING)
        self.access_log.append(f"{folder}/{doc_id}.md")
        return text

    def read_meta(self) -> dict[str, Any]:
        path = self._resolve("meta.json")
        self.access_log.append("meta.json")
        data: dict[str, Any] = json.loads(path.read_text(encoding=ENCODING))
        return data

    # Run-scoped raw, clean and KPI layers -----------------------------------
    def put(self, layer: Layer, name: str, rows: list[dict[str, Any]]) -> None:
        """Store a run-scoped table. Raw tables are write-once: originals are never overwritten."""
        if layer not in LAYERS:
            raise StorePathError(f"unknown layer: {layer}")
        if layer in WRITE_ONCE and (layer, name) in self._tables:
            raise LayerWriteError(f"{layer}.{name} is write-once and already exists")
        self._tables[(layer, name)] = [dict(row) for row in rows]

    def tables(self, layer: Layer) -> list[str]:
        return sorted(name for (lyr, name) in self._tables if lyr == layer)

    def get(self, layer: Layer, name: str) -> list[dict[str, Any]]:
        try:
            return [dict(row) for row in self._tables[(layer, name)]]
        except KeyError:
            raise KeyError(f"{layer}.{name} has not been built in this run") from None

    def has(self, layer: Layer, name: str) -> bool:
        return (layer, name) in self._tables
