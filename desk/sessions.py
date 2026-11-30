"""Local JSON conversation persistence."""

import json
import os
import re
import tempfile

from pathlib import Path


SESSION_DIR = Path("sessions")


def session_path(name):
    """Accept safe session names only."""

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError(
            "Use 1-64 letters, numbers, hyphens or underscores"
        )

    return SESSION_DIR / f"{name}.json"


def validate_history(history):
    """Validate complete user-assistant message pairs."""

    if not isinstance(history, list) or len(history) % 2:
        raise ValueError("Invalid session history")

    for index, message in enumerate(history):

        expected = "user" if index % 2 == 0 else "assistant"

        if (
            not isinstance(message, dict)
            or message.get("role") != expected
            or not isinstance(message.get("content"), str)
        ):
            raise ValueError("Invalid session message")


def save_session(name, history):
    """Save a session using an atomic file replacement."""

    path = session_path(name)

    validate_history(history)

    SESSION_DIR.mkdir(mode=0o700, exist_ok=True)
    SESSION_DIR.chmod(0o700)

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=SESSION_DIR,
            delete=False,
        ) as file:

            temporary = Path(file.name)

            json.dump(
                {
                    "version": 1,
                    "messages": history,
                },
                file,
                indent=2,
                ensure_ascii=False,
            )

        temporary.chmod(0o600)
        os.replace(temporary, path)

    finally:
        if temporary and temporary.exists():
            temporary.unlink()

    return path


def load_session(name):
    """Restore and validate a saved conversation."""

    path = session_path(name)

    if path.is_symlink():
        raise ValueError("Symbolic links are not allowed")

    if path.stat().st_size > 5_000_000:
        raise ValueError("Session file is too large")

    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported session version")

    history = data.get("messages")

    validate_history(history)

    return history
