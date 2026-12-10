"""Structured model output with validation and bounded repair (spec 03 design D3-8).

Copied into each block that asks a model for structured output: blocks never import each other.
The reply is untrusted: it is parsed as JSON, validated with a pydantic model, then checked by the
caller's `check` (for example "every quote is an exact substring of the source"). On failure the errors
are sent back once per repair attempt, up to `max_repairs`. A model error (timeout, unavailable) ends the
attempt; the caller then takes its rules fallback. Every call is recorded with tokens and cost.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from contract.model import Message, ModelClient, ModelError
from contract.records import RunRecord

T = TypeVar("T", bound=BaseModel)


@dataclass
class CallBudget:
    """A per-run cap on model calls. `capped` counts requests refused because the cap was reached."""

    max_calls: int
    used: int = 0
    capped: int = 0

    def take(self) -> bool:
        if self.used >= self.max_calls:
            self.capped += 1
            return False
        self.used += 1
        return True


@dataclass
class Outcome:
    value: BaseModel | None
    attempts: int = 0
    repairs: int = 0
    errors: list[str] = field(default_factory=list)
    stopped: str = ""  # "", "invalid", "model_error", "capped"


def _parse(text: str, reply_model: type[T]) -> tuple[T | None, list[str]]:
    body = text.strip()
    if body.startswith("```"):
        body = body.strip("`")
        body = body[body.find("{") :] if "{" in body else body
    try:
        data: Any = json.loads(body)
    except json.JSONDecodeError as exc:
        return None, [f"reply is not valid JSON: {exc.msg} at position {exc.pos}"]
    try:
        return reply_model.model_validate(data), []
    except ValidationError as exc:
        return None, [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]


def ask(
    model: ModelClient,
    messages: Sequence[Message],
    reply_model: type[T],
    check: Callable[[T], list[str]],
    *,
    max_repairs: int,
    budget: CallBudget,
    record: RunRecord,
) -> Outcome:
    """Ask for a reply matching `reply_model`; validate, check and repair at most `max_repairs` times."""
    history: list[Message] = [dict(m) for m in messages]
    outcome = Outcome(value=None)
    schema = reply_model.model_json_schema()
    for attempt in range(max_repairs + 1):
        if not budget.take():
            outcome.stopped = "capped"
            return outcome
        try:
            reply = model.complete(history, schema=schema)
        except ModelError as exc:
            outcome.errors.append(f"{type(exc).__name__}: {exc}")
            outcome.stopped = "model_error"
            return outcome
        outcome.attempts += 1
        record.model_call(reply.input_tokens, reply.output_tokens, reply.cost_usd)
        value, errors = _parse(reply.text, reply_model)
        if value is not None:
            errors = check(value)
            if not errors:
                outcome.value = value
                outcome.repairs = attempt
                return outcome
        outcome.errors = errors
        history += [
            {"role": "assistant", "content": reply.text},
            {
                "role": "user",
                "content": "Your reply was rejected. Fix these problems and reply with JSON only:\n- "
                + "\n- ".join(errors),
            },
        ]
    outcome.stopped = "invalid"
    outcome.repairs = max_repairs
    return outcome
