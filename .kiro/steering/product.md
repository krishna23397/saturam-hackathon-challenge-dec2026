# Product: Desk (Meridian Supply Co. customer-operations assistant)

Desk grows over 15 challenges from a one-line question answerer into a multi-user agent service.
CH01 to CH07 are built and tagged (`ch01` to `ch07`). We are now building CH08 to CH15.

## Who it is for
- Customer Operations Executive (daily questions, orders, drafts)
- Customer Operations Manager (approvals, quality)
- Finance and Pricing Analyst (pricing mismatches, audits)
- IT Administrator (access, cost, release)

## Product-owner rules
1. Business outcome first: every challenge states who benefits and what is measured.
2. Say "measured" only for numbers we actually ran. Everything else is "expected" or "not measured".
3. No ROI claim without a baseline (for example manual handling time).
4. Each challenge ends with its Break-it experiments run for real and written in NOTES.md.
5. Keep the order: a challenge exists because the previous one fell short.

## Definition of done for a challenge
Build list met, "Done when" checks demonstrated, tests passing, Break-it results recorded, limitations
listed, a learning page in `docs/learning/` and a decision page in `docs/decisions/`, git tag `chNN`.
