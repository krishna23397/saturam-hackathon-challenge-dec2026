"""Provider adapters offline: config never shows values, message/tool/schema mapping onto the Responses
API, reply parsing, cost only with prices, errors never echo request data, and provider resolution."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from contract.model import ModelError, ModelTimeout, ModelUnavailable, OfflineModel, load_model
from contract.providers import (
    AzureResponsesModel,
    PlaceholderModel,
    ProviderConfig,
    from_response,
    to_responses_input,
    to_responses_tools,
)
from usecase.env import load_env, resolve_provider

SECRET = "sk-test-NEVER-PRINT-0123456789"
ENV = {"AZURE_OPENAI_BASE_URL": "https://example.invalid/openai/v1", "AZURE_OPENAI_MODEL": "gpt-test",
       "AZURE_OPENAI_API_KEY": SECRET}  # fmt: skip


class FakeResponses:
    def __init__(self, reply: Any = None, error: Exception | None = None) -> None:
        self.reply, self.error = reply, error
        self.calls: list[dict[str, Any]] = []

    def create(self, **params: Any) -> Any:
        self.calls.append(params)
        if self.error is not None:
            raise self.error
        return self.reply


def model_with(reply: Any = None, error: Exception | None = None, env: dict[str, str] | None = None) -> Any:
    responses = FakeResponses(reply, error)
    model = AzureResponsesModel(ProviderConfig.from_env("azure", env or ENV),
                                client_factory=lambda cfg: SimpleNamespace(responses=responses))  # fmt: skip
    return model, responses


def text_reply(text: str, tin: int = 100, tout: int = 20) -> Any:
    return SimpleNamespace(
        output=[SimpleNamespace(type="message", content=[SimpleNamespace(type="output_text", text=text)])],
        usage=SimpleNamespace(input_tokens=tin, output_tokens=tout),
    )


def test_config_never_shows_values() -> None:
    cfg = ProviderConfig.from_env("azure", ENV)
    assert SECRET not in repr(cfg) and SECRET not in repr(AzureResponsesModel(cfg))
    assert cfg.missing() == [] and cfg.prices is None and not cfg.prices_verified
    assert ProviderConfig.from_env("azure", {}).missing() == list(ENV)


def test_loader_picks_adapters() -> None:
    assert isinstance(load_model(""), OfflineModel)
    assert isinstance(load_model("azure", ENV), AzureResponsesModel)
    bedrock = load_model("bedrock", {})
    assert isinstance(bedrock, PlaceholderModel) and bedrock.ready is False
    with pytest.raises(ModelUnavailable, match="not configured"):
        bedrock.complete([{"role": "user", "content": "hi"}])
    with pytest.raises(ModelUnavailable):
        load_model("not-a-provider", ENV)


def test_messages_tools_and_schema_map_onto_responses() -> None:
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "investigate D1"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "get_visits",
                                                              "arguments": {"store_id": "S1"}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "get_visits", "content": '{"ok": true}'},
    ]  # fmt: skip
    instructions, items = to_responses_input(messages)
    assert instructions == "rules"
    assert items[0] == {"role": "user", "content": "investigate D1"}
    assert items[1] == {"type": "function_call", "call_id": "c1", "name": "get_visits",
                        "arguments": '{"store_id": "S1"}'}  # fmt: skip
    assert items[2] == {"type": "function_call_output", "call_id": "c1", "output": '{"ok": true}'}
    tools = to_responses_tools([{"name": "get_visits", "description": "d", "parameters": {"type": "object"}}])
    assert tools[0]["type"] == "function" and tools[0]["parameters"]["properties"] == {}
    model, responses = model_with(text_reply('{"named": []}'))
    reply = model.complete(
        messages, schema={"type": "object"}, tools=[{"name": "get_visits", "parameters": {}}]
    )
    sent = responses.calls[0]
    assert sent["model"] == "gpt-test" and sent["instructions"] == "rules"
    assert sent["text"]["format"]["type"] == "json_schema" and sent["tools"][0]["name"] == "get_visits"
    assert reply.text == '{"named": []}' and reply.cost_usd == 0.0  # no prices configured


def test_tool_calls_and_cost_with_prices() -> None:
    reply = SimpleNamespace(
        output=[SimpleNamespace(type="function_call", call_id="k1", name="get_sales", arguments='{"a": 1}'),
                SimpleNamespace(type="function_call", call_id="k2", name="x", arguments="not json")],
        usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=500_000),
    )  # fmt: skip
    parsed = from_response(reply, (2.0, 8.0), "gpt-test")
    assert [(c.id, c.name, c.arguments) for c in parsed.tool_calls] == [
        ("k1", "get_sales", {"a": 1}), ("k2", "x", {"_unparsed_arguments": "not json"})
    ]  # fmt: skip
    assert parsed.cost_usd == pytest.approx(6.0)
    priced = ProviderConfig.from_env(
        "azure", {**ENV, "AZURE_INPUT_USD_PER_1M": "2", "AZURE_OUTPUT_USD_PER_1M": "8"}
    )
    assert priced.prices == (2.0, 8.0) and priced.prices_verified


def test_errors_never_echo_request_data() -> None:
    class APITimeoutError(Exception):
        pass

    class APIStatusError(Exception):
        status_code = 429

    model, _ = model_with(error=APITimeoutError(f"timeout with key {SECRET}"))
    with pytest.raises(ModelTimeout) as timeout:
        model.complete([{"role": "user", "content": "hi"}])
    model, _ = model_with(error=APIStatusError(f"rate limited {SECRET}"))
    with pytest.raises(ModelError) as failed:
        model.complete([{"role": "user", "content": "hi"}])
    assert SECRET not in str(timeout.value) and SECRET not in str(failed.value)
    assert "HTTP 429" in str(failed.value)


def test_provider_resolution_and_env_files(tmp_path: Path) -> None:
    near, far = tmp_path / "near.env", tmp_path / "far.env"
    far.write_text("LLM_PROVIDER=azure\nAZURE_OPENAI_MODEL=far\n", encoding="utf-8")
    near.write_text("# comment\nAZURE_OPENAI_MODEL='near'\n", encoding="utf-8")
    env = load_env((near, far), environ={})
    assert env["AZURE_OPENAI_MODEL"] == "near" and resolve_provider(None, env) == "azure"
    assert resolve_provider(None, {**env, "MODEL_PROVIDER": ""}) is None  # empty MODEL_PROVIDER: offline
    assert resolve_provider("", env) is None and resolve_provider("bedrock", env) == "bedrock"
    assert load_env((near, far), environ={"AZURE_OPENAI_MODEL": "real"})["AZURE_OPENAI_MODEL"] == "real"


def test_tests_run_offline() -> None:
    assert resolve_provider(None, load_env()) is None  # conftest forces MODEL_PROVIDER=""
