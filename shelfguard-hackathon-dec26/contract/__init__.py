"""ShelfGuard stand-in block contract (spec design D-1). Mirrors handbook section 4.

Replace this folder with the starter's `contract/` when it becomes available (spec task 7.3).
"""

from contract.agent_loop import AgentBudget, AgentResult, ToolSpec, run_agent_loop
from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context
from contract.graph import Graph
from contract.model import FakeModel, ModelClient, ModelError, ModelReply, ModelTimeout, ToolCall
from contract.outbox import Outbox
from contract.records import RunRecord
from contract.store import DataStore, KeyAccessError

__all__ = [
    "AgentBudget",
    "AgentResult",
    "BlockInput",
    "BlockModel",
    "BlockOutput",
    "BlockResult",
    "BlockSettings",
    "Context",
    "DataStore",
    "FakeModel",
    "Graph",
    "KeyAccessError",
    "ModelClient",
    "ModelError",
    "ModelReply",
    "ModelTimeout",
    "Outbox",
    "RunRecord",
    "ToolCall",
    "ToolSpec",
    "run_agent_loop",
]
