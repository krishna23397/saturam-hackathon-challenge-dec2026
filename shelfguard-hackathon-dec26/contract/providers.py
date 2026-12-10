"""Model provider placeholders (Azure, Bedrock). Configuration only; no network call is made yet.

The runner reads the variable names listed in `.env.example` and hands them here. A placeholder model
reports which variables are missing and fails every call cleanly with `ModelUnavailable`, so every
model-assisted step takes its deterministic fallback, exactly as offline. `ready` stays False until a real
adapter replaces `complete()`, so research code never reports a placeholder run as a model result.
Values are never printed: `repr` shows variable names only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from contract.model import Message, ModelReply, ModelUnavailable

REQUIRED: dict[str, tuple[str, ...]] = {
    "azure": ("AZURE_OPENAI_BASE_URL", "AZURE_OPENAI_MODEL", "AZURE_OPENAI_API_KEY"),
    "bedrock": ("AWS_DEFAULT_REGION", "BEDROCK_MODEL_ID"),
}
PRICE_KEYS = ("MODEL_INPUT_USD_PER_1M", "MODEL_OUTPUT_USD_PER_1M")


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
        keys = (*REQUIRED[provider], *PRICE_KEYS, "AWS_PROFILE")
        return cls(provider, {k: str(env[k]) for k in keys if str(env.get(k) or "").strip()})

    def missing(self) -> list[str]:
        return [k for k in REQUIRED[self.provider] if k not in self.values]

    @property
    def prices_verified(self) -> bool:
        return all(k in self.values for k in PRICE_KEYS)

    def __repr__(self) -> str:
        return f"ProviderConfig({self.provider}, set={sorted(self.values)}, missing={self.missing()})"


@dataclass
class PlaceholderModel:
    """Stands in for a provider adapter until one is implemented and the go-ahead for paid calls is given."""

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
