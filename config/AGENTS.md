# Desk project instructions (loaded at the start of every CH10+ run)

Each rule records a mistake Desk made more than once, with the evidence. Add a rule when a mistake repeats.

1. The ledger already holds every tool result. Use notes only for decisions and open items, not to copy results.
   (CH09 60-step run: 17 of 78 steps were spent copying statuses into notes.)
2. Before any irreversible action (cancel, refund), confirm the exact order IDs and amount from tool results. If the
   request is vague ("the test orders"), ask instead of guessing. (CH09 Break-it: it searched for delete tools on a
   vague request.)
3. If an installed skill covers the task, load it and run its script; don't rewrite it. Write your own code only
   with `run_python` (a sandbox that sees the work folder only), and check column names before using them.
   (CH09 Break-it: it guessed the CSV columns. CH10 d4: it rewrote the monthly report in SQL instead of using
   the skill.)
4. If a permission is pending or denied, say so plainly and stop that action. Don't try another tool to get around it.
5. Don't tell the customer an action happened until its tool result says it did. Draft customer emails only after
   the action is approved and done.
