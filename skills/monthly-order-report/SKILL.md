---
name: monthly-order-report
description: Monthly order report (order count, revenue and status mix for one month), computed by a script in the sandbox.
needs: orders.db
---
Use this when someone asks for a monthly order report or month totals.

1. Call run_skill_script with skill "monthly-order-report", script "report.py" and args ["YYYY-MM"]
   (for example ["2026-11"]). The harness copies a snapshot of the order database into the sandbox; the script
   can't change the real database.
2. The script prints JSON: orders, revenue (INR), average order value, a count per status and the top 5 customers.
3. Report those numbers as printed. Don't recompute or round them differently. Say which month and that it comes
   from the order database snapshot.
