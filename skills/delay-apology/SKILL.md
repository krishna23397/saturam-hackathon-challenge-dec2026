---
name: delay-apology
description: Apologise to a customer for delayed orders: one evidence-backed local draft per delayed order.
---
Use this when a customer's orders are late and an apology is needed.

1. Load the order tools with search_tools ("delayed orders", "order details", "stock level", "policy").
2. Find the orders delayed by more than the requested number of days (default 5). Pass the threshold as given,
   because the tool uses "strictly greater than".
3. For each delayed order: read the order, check stock for each line, and search the delivery or complaints policy.
4. Draft ONE email per order with draft_email. Put the order ID (for example MS-10422) in the subject and the body.
   Quote the policy citation, for example [shipping.md#1].
5. State only verified facts. Current stock is not a reservation and not a delivery date: don't promise either.
6. Drafts are local and never sent. Report how many drafts you saved.
