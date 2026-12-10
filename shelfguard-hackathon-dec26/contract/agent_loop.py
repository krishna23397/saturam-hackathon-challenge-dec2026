"""Agent loop helper: model decides, tools run, results feed back, until a stop condition (course C6-C7).

Stop conditions: final answer, max steps, token budget, cost budget, wall-clock timeout, the same tool call
repeated with the same arguments, and model failure. Tool failures go back to the model as structured
errors and never crash the loop. Pre-tool hooks can deny a call; post-tool hooks observe results.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from contract.model import Message, ModelClient, ModelError, ModelTimeout, ToolCall
from contract.records import RunRecord

STOP_FINAL = "final"
STOP_MAX_STEPS = "max_steps"
STOP_TOKENS = "token_budget"
STOP_COST = "cost_budget"
STOP_TIMEOUT = "timeout"
STOP_REPEAT = "repeated_call"
STOP_MODEL_TIMEOUT = "model_timeout"
STOP_MODEL_ERROR = "model_error"

PreToolHook = Callable[[str, Mapping[str, Any]], str | None]
"""Returns a denial reason, or None to allow."""
PostToolHook = Callable[[str, Mapping[str, Any], Mapping[str, Any]], None]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[[dict[str, Any]], Any]

    def schema(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


@dataclass(frozen=True)
class AgentBudget:
    max_steps: int = 6
    max_tokens: int = 8000
    timeout_s: float = 60.0
    max_cost_usd: float | None = None


@dataclass(frozen=True)
class ToolEvent:
    step: int
    name: str
    arguments: dict[str, Any]
    ok: bool
    result_chars: int
    error: str | None = None


@dataclass
class AgentResult:
    stop_reason: str
    final_text: str | None
    steps: int
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    events: list[ToolEvent] = field(default_factory=list)

    @property
    def finished(self) -> bool:
        return self.stop_reason == STOP_FINAL


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def _execute(
    call: ToolCall,
    tools: Mapping[str, ToolSpec],
    pre_hooks: Sequence[PreToolHook],
    post_hooks: Sequence[PostToolHook],
) -> dict[str, Any]:
    spec = tools.get(call.name)
    if spec is None:
        result = _error("unknown_tool", f"no tool named {call.name}")
    else:
        denial = next((r for hook in pre_hooks if (r := hook(call.name, call.arguments)) is not None), None)
        if denial is not None:
            result = _error("denied", denial)
        else:
            try:
                result = {"ok": True, "result": spec.fn(dict(call.arguments))}
            except Exception as exc:  # tool failures are data for the model, never crashes
                result = _error("tool_error", f"{type(exc).__name__}: {exc}")
    for post in post_hooks:
        post(call.name, call.arguments, result)
    return result


def run_agent_loop(
    model: ModelClient,
    messages: Sequence[Message],
    tools: Sequence[ToolSpec],
    budget: AgentBudget,
    *,
    record: RunRecord | None = None,
    pre_hooks: Sequence[PreToolHook] = (),
    post_hooks: Sequence[PostToolHook] = (),
    clock: Callable[[], float] = time.monotonic,
) -> AgentResult:
    by_name = {t.name: t for t in tools}
    schemas = [t.schema() for t in tools]
    history: list[Message] = [dict(m) for m in messages]
    seen: set[str] = set()
    result = AgentResult(stop_reason=STOP_MAX_STEPS, final_text=None, steps=0)
    start = clock()

    def stop(reason: str) -> AgentResult:
        result.stop_reason = reason
        return result

    while True:
        if result.steps >= budget.max_steps:
            return stop(STOP_MAX_STEPS)
        if clock() - start > budget.timeout_s:
            return stop(STOP_TIMEOUT)
        try:
            reply = model.complete(history, tools=schemas)
        except ModelTimeout:
            return stop(STOP_MODEL_TIMEOUT)
        except ModelError:
            return stop(STOP_MODEL_ERROR)

        result.steps += 1
        result.input_tokens += reply.input_tokens
        result.output_tokens += reply.output_tokens
        result.cost_usd += reply.cost_usd
        if record is not None:
            record.model_call(reply.input_tokens, reply.output_tokens, reply.cost_usd)

        if not reply.tool_calls:
            result.final_text = reply.text
            return stop(STOP_FINAL)
        if result.input_tokens + result.output_tokens > budget.max_tokens:
            return stop(STOP_TOKENS)
        if budget.max_cost_usd is not None and result.cost_usd > budget.max_cost_usd:
            return stop(STOP_COST)

        history.append(
            {
                "role": "assistant",
                "content": reply.text,
                "tool_calls": [
                    {"id": c.id, "name": c.name, "arguments": c.arguments} for c in reply.tool_calls
                ],
            }
        )
        for call in reply.tool_calls:
            key = json.dumps([call.name, call.arguments], sort_keys=True, default=str)
            if key in seen:
                return stop(STOP_REPEAT)
            seen.add(key)
            outcome = _execute(call, by_name, pre_hooks, post_hooks)
            content = json.dumps(outcome, sort_keys=True, default=str)
            error = None if outcome["ok"] else str(outcome["error"]["code"])
            result.events.append(
                ToolEvent(
                    result.steps, call.name, dict(call.arguments), bool(outcome["ok"]), len(content), error
                )
            )
            history.append({"role": "tool", "tool_call_id": call.id, "name": call.name, "content": content})
