"""monthly-order-report skill script. Runs INSIDE the sandbox (standard library only).

Reads orders_snapshot.db (a copy the harness puts in the work folder) and prints a JSON report for one month.
Usage: python report.py 2026-11
"""

import json
import re
import sqlite3
import sys

month = sys.argv[1] if len(sys.argv) > 1 else ""
if not re.fullmatch(r"\d{4}-\d{2}", month):
    print(json.dumps({"error": "MONTH_FORMAT: use YYYY-MM, for example 2026-11"}))
    sys.exit(2)

db = sqlite3.connect("file:orders_snapshot.db?mode=ro", uri=True)
rows = db.execute("SELECT id, customer, status, total FROM orders WHERE substr(order_date, 1, 7) = ?",
                  (month,)).fetchall()
statuses, customers = {}, {}
for _, customer, status, total in rows:
    statuses[status] = statuses.get(status, 0) + 1
    customers[customer] = customers.get(customer, 0) + (total or 0)
revenue = sum(total or 0 for *_, total in rows)
print(json.dumps({
    "month": month,
    "orders": len(rows),
    "revenue_inr": revenue,
    "average_order_value_inr": round(revenue / len(rows), 2) if rows else 0,
    "by_status": dict(sorted(statuses.items())),
    "top_customers_by_revenue": sorted(customers.items(), key=lambda kv: -kv[1])[:5],
    "source": "orders_snapshot.db (copy of data/orders.db)",
}, ensure_ascii=False))
