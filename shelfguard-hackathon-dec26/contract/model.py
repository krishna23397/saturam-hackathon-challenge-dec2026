"""Model interface handed to blocks. Blocks never import a provider SDK (handbook section 4).

`FakeModel` replays a script so tests run with no key. Real provider adapters (Bedrock, Azure) are added
in spec task 5.x and live only in this folder.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]


class ModelError(RuntimeError):
    """Any model failure. Callers fall back to rules or the analyst; the run never stops."""


class ModelTimeout(ModelError):
    """The provider did not answer in time."""


class ModelUnavailable(ModelError):
    """No provider configured, or a fake script ran out."""


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ModelReply:
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = "fake"


class ModelClient(Protocol):
    name: str

    def complete(
        self,
        messages: Sequence[Message],
        *,
        schema: dict[str, Any] | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> ModelReply: ...


@dataclass
class FakeModel:
    """Scripted model for tests. Each call returns (or raises) the next scripted item."""

    script: Iterable[ModelReply | Exception]
    name: str = "fake"
    calls: list[list[Message]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._items = list(self.script)

    def complete(
        self,
        messages: Sequence[Message],
        *,
        schema: dict[str, Any] | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> ModelReply:
        self.calls.append([dict(m) for m in messages])
        if not self._items:
            raise ModelUnavailable("fake model script exhausted")
        item = self._items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@dataclass
class OfflineModel:
    """Used when MODEL_PROVIDER is empty: every call fails cleanly so callers take their fallback."""

    name: str = "offline"

    def complete(
        self,
        messages: Sequence[Message],
        *,
        schema: dict[str, Any] | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
    ) -> ModelReply:
        raise ModelUnavailable("no model provider configured (MODEL_PROVIDER is empty)")


def load_model(provider: str | None, env: Mapping[str, str] | None = None) -> ModelClient:
    """Return the model for a provider name. Only the runner calls this; blocks receive the result.

    Empty provider: offline. `azure` / `bedrock`: a placeholder that reads its settings from `env` and fails
    every call cleanly until a real adapter is added. Anything else raises ModelUnavailable.
    """
    if not provider:
        return OfflineModel()
    from contract.providers import PlaceholderModel, ProviderConfig

    return PlaceholderModel(ProviderConfig.from_env(provider, env or {}))
