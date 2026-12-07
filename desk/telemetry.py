"""CH13: OpenTelemetry-shaped spans (GenAI semantic-convention attribute names) written as JSONL, redacted.

Not an OTel SDK export: no collector or backend is configured here (gap). Each span: trace_id, span_id, parent_id,
name, kind, start, duration_ms, status, attributes (gen_ai.request.model, gen_ai.usage.input_tokens, ...)."""

import contextlib
import contextvars
import json
import os
import time
import uuid
from pathlib import Path

from desk.guardrails import redact

FILE = Path(os.getenv("DESK_SPANS", "reports/spans.jsonl"))
_current = contextvars.ContextVar("span", default=None)


@contextlib.contextmanager
def span(name, kind="internal", **attributes):
    parent = _current.get()
    record = dict(trace_id=parent["trace_id"] if parent else uuid.uuid4().hex, span_id=uuid.uuid4().hex[:16],
                  parent_id=parent["span_id"] if parent else None, name=name, kind=kind, start=time.time(),
                  attributes=dict(attributes))
    token, started, record["status"] = _current.set(record), time.monotonic(), "OK"
    try:
        yield record["attributes"]
    except Exception as error:
        record["status"], record["attributes"]["error.type"] = "ERROR", type(error).__name__
        raise
    finally:
        _current.reset(token)
        record["duration_ms"] = round((time.monotonic() - started) * 1000, 1)
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with FILE.open("a", encoding="utf-8") as f:
            f.write(redact(json.dumps(record, ensure_ascii=False, default=str)) + "\n")


def model_span(agent, model):
    return span(f"chat {model}", "client", **{"gen_ai.operation.name": "chat", "gen_ai.request.model": model,
                                              "gen_ai.agent.name": agent})
