"""Run record: what a block did (reads, writes, model calls, cost, decisions). Handbook section 4, rule 4."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class WriteRecord(BaseModel):
    """One write. `performed` is False in dry run: the write was only planned."""

    model_config = ConfigDict(extra="forbid")

    target: str
    kind: str
    performed: bool


class DecisionRecord(BaseModel):
    """One decision a block made, for example a finding or a route."""

    model_config = ConfigDict(extra="forbid")

    subject: str
    outcome: str
    reason: str = ""


class RunRecord(BaseModel):
    """The record every block returns alongside its output."""

    model_config = ConfigDict(extra="forbid")

    block: str
    dry_run: bool = True
    reads: list[str] = Field(default_factory=list)
    writes: list[WriteRecord] = Field(default_factory=list)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    decisions: list[DecisionRecord] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)

    def read(self, source: str) -> None:
        if source not in self.reads:
            self.reads.append(source)

    def wrote(self, target: str, kind: str, performed: bool) -> None:
        self.writes.append(WriteRecord(target=target, kind=kind, performed=performed))

    def model_call(self, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
        self.model_calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cost_usd += cost_usd

    def decide(self, subject: str, outcome: str, reason: str = "") -> None:
        self.decisions.append(DecisionRecord(subject=subject, outcome=outcome, reason=reason))

    def error(self, message: str) -> None:
        self.errors.append(message)
