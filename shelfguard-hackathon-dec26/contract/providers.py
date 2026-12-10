"""Model provider adapters, created only by the runner (blocks receive the result through Context).

- `azure`: the Azure OpenAI Responses API (same call the Desk project uses), via `openai==3.60.0`.
  Contract messages, tools and structured-output schemas are mapped onto Responses input items.
- `bedrock`: placeholder. Every call fails cleanly with ModelUnavailable, so model-assisted steps take
  their deterministic fallback, exactly as offline. `ready` stays False so research code never reports a
  placeholder run as a model result.

Settings come from the variable names in `.env.example` (and the Desk names AZURE_INPUT_USD_PER_1M /
AZURE_OUTPUT_USD_PER_1M for prices). Values are never printed: `repr` shows variable names only, and
provider errors are reduced to their type and status so a key can never reach a log.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from contract.model import Message, ModelError, ModelReply, ModelTimeout, ModelUnavailable, ToolCall

REQUIRED: dict[str, tuple[str, ...]] = {
    "azure": ("AZURE_OPENAI_BASE_URL", "AZURE_OPENAI_MODEL", "AZURE_OPENAI_API_KEY"),
    "bedrock": ("AWS_DEFAULT_REGION", "BEDROCK_MODEL_ID"),
}
PRICE_KEYS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    p: (("MODEL_INPUT_USD_PER_1M", f"{p.upper()}_INPUT_USD_PER_1M"),
        ("MODEL_OUTPUT_USD_PER_1M", f"{p.upper()}_OUTPUT_USD_PER_1M"))
    for p in ("azure", "bedrock")
}  # fmt: skip
OPTIONAL = ("AWS_PROFILE", "MODEL_MAX_OUTPUT_TOKENS", "MAX_OUTPUT_TOKENS", "REQUEST_TIMEOUT_SECONDS")


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    values: Mapping[str, str] = field(repr=False, default_factory=dict)

    @classmethod
    def from_env(cls, provider: str, env: Mapping[str, str]) -> ProviderConfig:
        if provider not in REQUIRED:
            raise ModelUnavailable(
                f"unknown model provider: {provider!r} (expected one of {sorted(REQUIRED)})"
            )
        prices = [k for pair in PRICE_KEYS[provider] for k in pair]
        keys = (*REQUIRED[provider], *prices, *OPTIONAL)
        return cls(provider, {k: str(env[k]) for k in keys if str(env.get(k) or "").strip()})

    def missing(self) -> list[str]:
        return [k for k in REQUIRED[self.provider] if k not in self.values]

    def _first(self, names: Sequence[str]) -> float | None:
        for n in names:
            if n in self.values:
                try:
                    return float(self.values[n])
                except ValueError:
                    return None
        return None

    @property
    def prices(self) -> tuple[float, float] | None:
        """USD per 1M input and output tokens, or None when not configured (cost stays unknown)."""
        inp, out = (self._first(names) for names in PRICE_KEYS[self.provider])
        return (inp, out) if inp is not None and out is not None else None

    @property
    def prices_verified(self) -> bool:
        return self.prices is not None

    def number(self, names: Sequence[str], default: float) -> float:
        value = self._first(names)
        return value if value is not None and value > 0 else default

    def __repr__(self) -> str:
        return f"ProviderConfig({self.provider}, set={sorted(self.values)}, missing={self.missing()})"


@dataclass
class PlaceholderModel:
    """Stands in for a provider adapter that is not implemented (Bedrock)."""

    config: ProviderConfig
    ready: bool = False
    name: str = ""

    def __post_init__(self) -> None:
        self.name = f"{self.config.provider}-placeholder"

    def complete(
        self,
        messages: Sequence[Message],
        *,
        schema: dict[str, Any] | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> ModelReply:
        missing = self.config.missing()
        if missing:
            raise ModelUnavailable(
                f"{self.config.provider} not configured; set in .env: {', '.join(missing)}"
            )
        raise ModelUnavailable(f"{self.config.provider} adapter is a placeholder; no call was made")


# --------------------------------------------------------------------------------------------- azure
def to_responses_input(messages: Sequence[Message]) -> tuple[str, list[dict[str, Any]]]:
    """Contract messages -> (instructions, Responses input items). Pure, so it is tested offline."""
    instructions: list[str] = []
    items: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role")
        content = "" if m.get("content") is None else str(m.get("content"))
        if role == "system":
            instructions.append(content)
        elif role == "user":
            items.append({"role": "user", "content": content})
        elif role == "assistant":
            if content:
                items.append({"role": "assistant", "content": content})
            for c in m.get("tool_calls") or []:
                items.append({
                    "type": "function_call",
                    "call_id": str(c["id"]),
                    "name": str(c["name"]),
                    "arguments": json.dumps(c.get("arguments") or {}, sort_keys=True, default=str),
                })  # fmt: skip
        elif role == "tool":
            items.append(
                {"type": "function_call_output", "call_id": str(m["tool_call_id"]), "output": content}
            )
    return "\n\n".join(instructions), items


def to_responses_tools(tools: Sequence[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out = []
    for t in tools or []:
        params = dict(t.get("parameters") or {"type": "object", "properties": {}})
        params.setdefault("type", "object")
        params.setdefault("properties", {})
        out.append({"type": "function", "name": t["name"], "description": t.get("description", ""),
                    "parameters": params, "strict": False})  # fmt: skip
    return out


def _field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def from_response(response: Any, prices: tuple[float, float] | None, model: str) -> ModelReply:
    calls: list[ToolCall] = []
    texts: list[str] = []
    for item in _field(response, "output", None) or []:
        kind = _field(item, "type")
        if kind == "function_call":
            raw = _field(item, "arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except (ValueError, TypeError):
                args = {"_unparsed_arguments": str(raw)}
            if not isinstance(args, dict):
                args = {"_unparsed_arguments": args}
            calls.append(
                ToolCall(str(_field(item, "call_id") or _field(item, "id")), str(_field(item, "name")), args)
            )
        elif kind == "message":
            for part in _field(item, "content", None) or []:
                if _field(part, "type") in ("output_text", "text"):
                    texts.append(str(_field(part, "text") or ""))
    usage = _field(response, "usage", None)
    tin = int(_field(usage, "input_tokens", 0) or 0)
    tout = int(_field(usage, "output_tokens", 0) or 0)
    cost = (tin * prices[0] + tout * prices[1]) / 1_000_000 if prices else 0.0
    return ModelReply(text="".join(texts), tool_calls=tuple(calls), input_tokens=tin, output_tokens=tout,
                      cost_usd=cost, model=model)  # fmt: skip


@dataclass
class AzureResponsesModel:
    """Azure OpenAI through the Responses API. `client_factory` is injectable for offline tests."""

    config: ProviderConfig
    client_factory: Callable[[ProviderConfig], Any] | None = None
    ready: bool = True
    name: str = ""
    _client: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.name = f"azure:{self.config.values.get('AZURE_OPENAI_MODEL', '?')}"

    def _get_client(self) -> Any:
        if self._client is None:
            if self.client_factory is not None:
                self._client = self.client_factory(self.config)
            else:
                import openai  # imported only when a live model is used

                v = self.config.values
                self._client = openai.OpenAI(
                    api_key=v["AZURE_OPENAI_API_KEY"],
                    base_url=v["AZURE_OPENAI_BASE_URL"],
                    timeout=self.config.number(("REQUEST_TIMEOUT_SECONDS",), 60.0),
                    max_retries=2,
                )
        return self._client

    def complete(
        self,
        messages: Sequence[Message],
        *,
        schema: dict[str, Any] | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> ModelReply:
        missing = self.config.missing()
        if missing:
            raise ModelUnavailable(f"azure not configured; set in .env: {', '.join(missing)}")
        instructions, items = to_responses_input(messages)
        params: dict[str, Any] = {
            "model": self.config.values["AZURE_OPENAI_MODEL"],
            "input": items,
            "max_output_tokens": int(
                self.config.number(("MODEL_MAX_OUTPUT_TOKENS", "MAX_OUTPUT_TOKENS"), 2000)
            ),
        }
        if instructions:
            params["instructions"] = instructions
        if tools:
            params["tools"] = to_responses_tools(tools)
        if schema:
            params["text"] = {
                "format": {"type": "json_schema", "name": "reply", "schema": schema, "strict": False}
            }
        try:
            response = self._get_client().responses.create(**params)
        except Exception as exc:  # reduce to type and status: never echo request data or credentials
            status = getattr(exc, "status_code", None)
            label = f"{type(exc).__name__}" + (f" (HTTP {status})" if status else "")
            if "Timeout" in type(exc).__name__:
                raise ModelTimeout(f"azure timed out: {label}") from None
            raise ModelError(f"azure call failed: {label}") from None
        return from_response(response, self.config.prices, params["model"])


def build_model(provider: str, env: Mapping[str, str]) -> Any:
    config = ProviderConfig.from_env(provider, env)
    if provider == "azure":
        return AzureResponsesModel(config)
    return PlaceholderModel(config)
