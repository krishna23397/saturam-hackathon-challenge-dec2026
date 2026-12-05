"""CH07: order discovery and local email drafting."""

import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from contextlib import closing

from desk.business_tools import (
    connect_readonly,
    BusinessToolError,
)

import os

# DESK_OUTBOX lets tests redirect drafts; the default is unchanged.
OUTBOX = Path(os.getenv("DESK_OUTBOX", "outbox"))


def find_delayed_orders(customer, min_delay_days=5):
    """Discover delayed orders dynamically."""

    as_of = date.today().isoformat()

    with closing(connect_readonly()) as conn:
        rows = conn.execute(
            """
            SELECT id, customer, status,
                   expected_date,
                   CAST(
                       julianday(?) -
                       julianday(expected_date)
                       AS INTEGER
                   ) AS delay_days
            FROM orders
            WHERE LOWER(customer) = LOWER(?)
              AND status = 'delayed'
              AND julianday(?) -
                  julianday(expected_date) > ?
            ORDER BY id
            LIMIT 101
            """,
            (
                as_of,
                customer,
                as_of,
                min_delay_days,
            ),
        ).fetchall()

    return {
        "customer": customer,
        "as_of": as_of,
        "returned_count": min(len(rows), 100),
        "truncated": len(rows) > 100,
        "orders": [dict(row) for row in rows[:100]],
        "source": "orders.db:orders",
    }


def draft_email(to, subject, body):
    """Save a local draft. Never send an email."""

    OUTBOX.mkdir(parents=True, exist_ok=True)

    draft_id = str(uuid.uuid4())

    payload = {
        "draft_id": draft_id,
        "to": to,
        "subject": subject,
        "body": body,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "draft",
        "sent": False,
    }

    path = OUTBOX / f"{draft_id}.json"

    with path.open("x", encoding="utf-8") as file:
        json.dump(payload, file, indent=2,
                  ensure_ascii=False)

    return {
        "draft_id": draft_id,
        "path": str(path),
        "status": "draft",
        "sent": False,
    }
