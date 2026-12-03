"""CH07 bounded autonomy controls."""
import json
import time
from collections import Counter
from dataclasses import dataclass, field
from math import isfinite

@dataclass
class AgentBudget:
    max_steps: int = 15
    max_tokens: int = 60000
    max_seconds: float = 180
    max_tool_calls: int = 50
    max_identical_calls: int = 2
    max_cost_usd: float | None = None
    steps: int = 0
    tokens: int = 0
    tool_calls: int = 0
    known_cost_usd: float = 0.0
    usage_complete: bool = True
    cost_complete: bool = True
    started: float = field(default_factory=time.monotonic)
    seen_calls: Counter = field(default_factory=Counter)

    def __post_init__(self):
        for value in (self.max_steps, self.max_tokens, self.max_tool_calls, self.max_identical_calls):
            if type(value) is not int or value <= 0:
                raise ValueError("Invalid integer budget")
        for value in (self.max_seconds, self.max_cost_usd):
            if value is not None and (not isfinite(value) or value <= 0):
                raise ValueError("Invalid budget")

    def elapsed(self):
        return time.monotonic() - self.started

    def remaining_seconds(self):
        return max(0, self.max_seconds - self.elapsed())

    def stop_reason(self):
        if self.elapsed() >= self.max_seconds: return "TIME_BUDGET"
        if not self.usage_complete: return "USAGE_UNKNOWN"
        if self.tokens >= self.max_tokens: return "TOKEN_BUDGET"
        if self.max_cost_usd is not None:
            if not self.cost_complete: return "COST_UNKNOWN"
            if self.known_cost_usd >= self.max_cost_usd: return "COST_BUDGET"
        return None

    def before_model(self, reserved_tokens, reserved_cost=None):
        reason = self.stop_reason()
        if reason: return reason
        if self.steps >= self.max_steps: return "STEP_BUDGET"
        if type(reserved_tokens) is not int or reserved_tokens <= 0: raise ValueError("Invalid reservation")
        if self.tokens + reserved_tokens > self.max_tokens: return "TOKEN_BUDGET"
        if self.max_cost_usd is not None:
            if reserved_cost is None: return "COST_UNKNOWN"
            if not isfinite(reserved_cost) or reserved_cost < 0: raise ValueError("Invalid cost reservation")
            if self.known_cost_usd + reserved_cost > self.max_cost_usd: return "COST_BUDGET"
        self.steps += 1
        return None

    def record_usage(self, tokens, cost):
        if type(tokens) is not int or tokens < 0: self.usage_complete = False
        else: self.tokens += tokens
        if cost is None or not isfinite(cost) or cost < 0: self.cost_complete = False
        else: self.known_cost_usd += cost

    def before_tool(self, name, arguments):
        reason = self.stop_reason()
        if reason: return reason
        if self.tool_calls >= self.max_tool_calls: return "TOOL_BUDGET"
        try:
            normalized = json.dumps(json.loads(arguments), sort_keys=True, separators=(",", ":"))
        except (ValueError, TypeError, RecursionError):
            normalized = str(arguments)
        key = (name, normalized)
        if self.seen_calls[key] >= self.max_identical_calls: return "REPEATED_CALL"
        self.seen_calls[key] += 1
        self.tool_calls += 1
        return None

    def summary(self):
        return dict(steps=self.steps, tokens=self.tokens, tool_calls=self.tool_calls,
                    usage_complete=self.usage_complete, known_cost_usd=self.known_cost_usd if self.cost_complete else None,
                    elapsed_seconds=round(self.elapsed(),3), max_steps=self.max_steps, max_tokens=self.max_tokens,
                    max_seconds=self.max_seconds, max_tool_calls=self.max_tool_calls, max_cost_usd=self.max_cost_usd, max_identical_calls=self.max_identical_calls)
