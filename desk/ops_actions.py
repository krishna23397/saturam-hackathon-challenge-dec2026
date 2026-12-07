"""CH10: write actions the harness must control. MOCK: they record to a ledger file and never change orders.db.

The brief needs tools worth guarding ("cancel_order asks, refund above ₹10,000 is denied"). These reuse the CH06
gateway (strict contracts, audit, controlled errors) through ACTIONS_REGISTRY. They check the order exists using the
read-only database connection, then append one line to the ledger. Seed data is never written.
"""

import json
import os
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from pydantic import Field

from desk.agent_registry import AGENT_REGISTRY
from desk.business_tools import BusinessToolError, connect_readonly
from desk.tool_contracts import StrictContract

LEDGER = Path(os.getenv("DESK_ACTIONS", "actions/ledger.jsonl"))
ORDER_ID = r"^MS-\d{5}$"


class CancelOrderArguments(StrictContract):
    order_id: str = Field(pattern=ORDER_ID)
    reason: str = Field(min_length=3, max_length=300)


class RefundArguments(StrictContract):
    order_id: str = Field(pattern=ORDER_ID)
    amount: int = Field(ge=1, le=10_000_000, description="Refund amount in whole rupees")
    reason: str = Field(min_length=3, max_length=300)


def _order(order_id):
    with closing(connect_readonly()) as conn:
        row = conn.execute("SELECT id, customer, status, total FROM orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise BusinessToolError("ORDER_NOT_FOUND", "No matching order was found.")
    return dict(row)


def _record(action, **fields):
    entry = dict(action_id=str(uuid.uuid4()), action=action, at=datetime.now(timezone.utc).isoformat(),
                 mock=True, **fields)
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        file.flush()
        os.fsync(file.fileno())
    return entry


def cancel_order(order_id, reason):
    order = _order(order_id)
    if order["status"] in ("shipped", "delivered", "cancelled"):
        raise BusinessToolError("NOT_CANCELLABLE", f"Order status is {order['status']}; it cannot be cancelled.")
    entry = _record("cancel_order", order_id=order_id, reason=reason, previous_status=order["status"])
    return {"recorded": True, "action_id": entry["action_id"], "mock": True,
            "note": "Recorded in the actions ledger only; the order database was not changed."}


def find_by_key(key):
    """CH11: the ledger entry already written for this idempotency key, if any."""
    if not key or not LEDGER.exists():
        return None
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("idempotency_key") == key:
            return entry
    return None


def issue_refund(order_id, amount, reason, idempotency_key=None):
    # CH11: the same key never refunds twice, even if the caller crashed after the refund and retried.
    done = find_by_key(idempotency_key)
    if done:
        return {"recorded": True, "action_id": done["action_id"], "mock": True, "replayed": True,
                "note": "Already done for this idempotency key; not repeated."}
    order = _order(order_id)
    if amount > (order["total"] or 0):
        raise BusinessToolError("REFUND_EXCEEDS_TOTAL", "Refund amount is more than the order total.")
    entry = _record("issue_refund", order_id=order_id, amount=amount, reason=reason, customer=order["customer"],
                    **({"idempotency_key": idempotency_key} if idempotency_key else {}))
    return {"recorded": True, "action_id": entry["action_id"], "mock": True,
            "note": "Mock refund recorded in the actions ledger only; no money moved."}


ACTIONS_REGISTRY = {
    **AGENT_REGISTRY,
    "cancel_order": (CancelOrderArguments, cancel_order,
                     "Cancel an order that has not shipped. Irreversible business action: needs permission. "
                     "Give the exact order ID and the reason."),
    "issue_refund": (RefundArguments, issue_refund,
                     "Refund an amount in whole rupees on an existing order. Irreversible business action: needs "
                     "permission; large refunds need a manager. Give the exact order ID, amount and reason."),
}
