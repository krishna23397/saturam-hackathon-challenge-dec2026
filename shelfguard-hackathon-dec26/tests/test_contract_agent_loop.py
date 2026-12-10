"""Agent loop behaviour with the scripted fake model: every stop condition, tool errors and hooks."""

from __future__ import annotations

from typing import Any

import pytest

from contract.agent_loop import (
    STOP_FINAL,
    STOP_MAX_STEPS,
    STOP_MODEL_ERROR,
    STOP_MODEL_TIMEOUT,
    STOP_REPEAT,
    STOP_TIMEOUT,
    STOP_TOKENS,
    AgentBudget,
    ToolSpec,
    run_agent_loop,
)
from contract.model import (
    FakeModel,
    ModelReply,
    ModelTimeout,
    ModelUnavailable,
    OfflineModel,
    ToolCall,
    load_model,
)
from contract.records import RunRecord


def _lookup(args: dict[str, Any]) -> dict[str, Any]:
    if args["id"] == "BAD":
        raise ValueError("no such id")
    return {"id": args["id"], "fee": 100000}


TOOLS = [ToolSpec("lookup", "Look up an agreement by id.", {"type": "object"}, _lookup)]
MESSAGES = [{"role": "user", "content": "check D001"}]


def call(cid: str, ident: str, tokens: int = 10) -> ModelReply:
    return ModelReply(tool_calls=(ToolCall(cid, "lookup", {"id": ident}),), input_tokens=tokens)


def test_tool_then_final_answer_records_usage() -> None:
    model = FakeModel([call("c1", "A001"), ModelReply(text="done", input_tokens=5, cost_usd=0.01)])
    record = RunRecord(block="t")
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget(), record=record)
    assert result.stop_reason == STOP_FINAL and result.finished
    assert result.final_text == "done" and result.steps == 2
    assert [e.name for e in result.events] == ["lookup"] and result.events[0].ok
    assert record.model_calls == 2 and record.input_tokens == 15
    tool_msg = model.calls[1][-1]
    assert tool_msg["role"] == "tool" and '"fee": 100000' in tool_msg["content"]


def test_tool_failure_is_returned_as_structured_error() -> None:
    model = FakeModel([call("c1", "BAD"), ModelReply(text="gave up")])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget())
    assert result.finished and result.events[0].error == "tool_error"
    assert '"code": "tool_error"' in model.calls[1][-1]["content"]


def test_unknown_tool_is_an_error_not_a_crash() -> None:
    model = FakeModel([ModelReply(tool_calls=(ToolCall("c1", "delete_all", {}),)), ModelReply(text="ok")])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget())
    assert result.events[0].error == "unknown_tool"


def test_stops_at_max_steps() -> None:
    model = FakeModel([call(f"c{i}", f"A00{i}") for i in range(5)])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget(max_steps=3))
    assert result.stop_reason == STOP_MAX_STEPS and result.steps == 3


def test_stops_on_repeated_identical_call() -> None:
    model = FakeModel([call("c1", "A001"), call("c2", "A001")])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget())
    assert result.stop_reason == STOP_REPEAT


def test_stops_on_token_budget() -> None:
    model = FakeModel([call("c1", "A001", tokens=9000)])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget(max_tokens=8000))
    assert result.stop_reason == STOP_TOKENS and not result.events


def test_stops_on_wall_clock_timeout() -> None:
    ticks = iter([0.0, 0.0, 100.0])
    model = FakeModel([call("c1", "A001"), ModelReply(text="late")])
    result = run_agent_loop(model, MESSAGES, TOOLS, AgentBudget(timeout_s=60), clock=lambda: next(ticks))
    assert result.stop_reason == STOP_TIMEOUT


@pytest.mark.parametrize(
    ("error", "reason"),
    [(ModelTimeout("slow"), STOP_MODEL_TIMEOUT), (ModelUnavailable("x"), STOP_MODEL_ERROR)],
)
def test_model_failure_stops_cleanly(error: Exception, reason: str) -> None:
    result = run_agent_loop(FakeModel([error]), MESSAGES, TOOLS, AgentBudget())
    assert result.stop_reason == reason and result.final_text is None


def test_pre_hook_denies_and_post_hook_observes() -> None:
    seen: list[str] = []
    model = FakeModel([call("c1", "A001"), ModelReply(text="ok")])
    result = run_agent_loop(
        model,
        MESSAGES,
        TOOLS,
        AgentBudget(),
        pre_hooks=[lambda name, args: "read-only scope" if args.get("id") == "A001" else None],
        post_hooks=[lambda name, args, res: seen.append(str(res["ok"]))],
    )
    assert result.events[0].error == "denied" and seen == ["False"]


def test_offline_model_and_loader() -> None:
    assert isinstance(load_model(""), OfflineModel)
    with pytest.raises(ModelUnavailable):
        OfflineModel().complete(MESSAGES)
    with pytest.raises(ModelUnavailable):
        load_model("not-a-provider")
    with pytest.raises(ModelUnavailable):
        FakeModel([]).complete(MESSAGES)
