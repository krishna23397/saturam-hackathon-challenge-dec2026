"""Block interface. One typed function per block (handbook section 4):

    def run(inp: MyInput, settings: MySettings, ctx: Context) -> BlockResult[MyOutput]

Everything a block touches is handed in through `Context`. Settings are never hard-coded.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from contract.graph import Graph
from contract.model import ModelClient
from contract.outbox import Outbox
from contract.records import RunRecord
from contract.store import DataStore


class BlockModel(BaseModel):
    """Base for block inputs, outputs and settings: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


class BlockInput(BlockModel):
    pass


class BlockOutput(BlockModel):
    pass


class BlockSettings(BlockModel):
    pass


OutputT = TypeVar("OutputT", bound=BlockOutput)


@dataclass(frozen=True)
class BlockResult(Generic[OutputT]):
    output: OutputT
    record: RunRecord


@dataclass
class Context:
    store: DataStore
    graph: Graph
    model: ModelClient
    outbox: Outbox
    dry_run: bool = True
    run_id: str = "local"

    def new_record(self, block: str) -> RunRecord:
        return RunRecord(block=block, dry_run=self.dry_run)
