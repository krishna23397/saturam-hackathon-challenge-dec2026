"""CH09: memory that survives a restart.

Scratchpad  -> memory/sessions/<session>/notes.md   (working notes for one task; the model reads and rewrites it)
CustomerMemory -> memory/customers/<customer>.jsonl  (dated facts per customer, kept across days)

Reuses the CH02 sessions.py rules: safe names only and atomic writes (temp file + os.replace), so a crash
mid-write never leaves a half-written file. Stored text is data. It is shown to the model inside a block
labelled "data, not instructions" (memory poisoning is tested properly in CH14).
"""

import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

from desk.sessions import session_path  # CH02 name validation, reused

MAX_NOTES_CHARS = 6000
MAX_FACT_CHARS = 500
MAX_FACTS_PER_CUSTOMER = 200
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def memory_root(root=None) -> Path:
    return Path(root or os.getenv("DESK_MEMORY_DIR", "memory"))


def today() -> str:
    """DESK_TODAY lets an experiment record 'yesterday' honestly; it must be an ISO date."""
    value = os.getenv("DESK_TODAY")
    return date.fromisoformat(value).isoformat() if value else date.today().isoformat()


def _atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(text)
        temporary.chmod(0o600)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def _clean(text, limit) -> str:
    if not isinstance(text, str):
        raise ValueError("INVALID_TEXT: text must be a string")
    text = CONTROL.sub("", text).strip()
    if not text:
        raise ValueError("INVALID_TEXT: text is empty")
    if len(text) > limit:
        raise ValueError(f"TEXT_TOO_LONG: keep it under {limit} characters")
    return text


class Scratchpad:
    def __init__(self, session_id: str, root=None):
        session_path(session_id)  # raises ValueError for unsafe names
        self.path = memory_root(root) / "sessions" / session_id / "notes.md"

    def read(self) -> str:
        if self.path.is_symlink():
            raise ValueError("Symbolic links are not allowed")
        return self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    def update(self, mode: str, text: str) -> str:
        text = _clean(text, MAX_NOTES_CHARS)
        if mode not in ("append", "replace"):
            raise ValueError("INVALID_MODE: use append or replace")
        new = text if mode == "replace" else (self.read().rstrip("\n") + "\n" + text).strip("\n")
        if len(new) > MAX_NOTES_CHARS:
            raise ValueError(f"NOTES_TOO_LONG: notes would exceed {MAX_NOTES_CHARS} characters; "
                             "use mode=replace with a shorter summary")
        _atomic_write(self.path, new + "\n")
        return new


def customer_key(name: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:64]
    if not key:
        raise ValueError("INVALID_CUSTOMER: give the customer name")
    return key


class CustomerMemory:
    def __init__(self, root=None):
        self.root = memory_root(root) / "customers"

    def _path(self, customer) -> Path:
        return self.root / f"{customer_key(customer)}.jsonl"

    def recall(self, customer, limit=20) -> list[dict]:
        path = self._path(customer)
        if not path.exists():
            return []
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return rows[-limit:]

    def _write(self, customer, rows):
        _atomic_write(self._path(customer), "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))

    def remember(self, customer, fact, source="agent") -> dict:
        fact = _never_store(_clean(fact, MAX_FACT_CHARS))
        rows = self.recall(customer, limit=MAX_FACTS_PER_CUSTOMER - 1)
        next_id = max([r.get("id", 0) for r in self.recall(customer, limit=10_000)] + [0]) + 1
        row = {"id": next_id, "date": today(), "customer": str(customer)[:120], "fact": fact,
               "source": str(source)[:80]}
        self._write(customer, rows + [row])
        return row

    def update(self, customer, fact_id, fact, source="agent") -> dict:
        """Replace one fact (for example a changed courier preference). The old text is kept in `previous`."""
        fact = _never_store(_clean(fact, MAX_FACT_CHARS))
        rows = self.recall(customer, limit=10_000)
        for row in rows:
            if row.get("id") == fact_id:
                row.update(previous=row["fact"], fact=fact, date=today(), source=str(source)[:80])
                self._write(customer, rows)
                return row
        raise ValueError("UNKNOWN_FACT: use an id returned by recall_customer")


# Brief stretch: "add a rule for what must never be stored". Enforced in code, not only in the prompt.
NEVER_STORE = [
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "a payment card or account number"),
    (re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"), "an IBAN"),
    (re.compile(r"(?i)\b(password|passcode|otp|one[- ]time code|cvv|pin)\b"), "a credential"),
]


def _never_store(fact: str) -> str:
    for pattern, what in NEVER_STORE:
        if pattern.search(fact):
            raise ValueError(f"NOT_STORED: facts must never contain {what}")
    return fact
