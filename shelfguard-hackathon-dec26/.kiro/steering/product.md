---
inclusion: always
---

# Product: ShelfGuard (Gradient ROIzor hackathon, statement 3, CPG)

## Sources and precedence
All sources live in `docs/shelfguard/`, in this order of precedence:
1. `Statement_3_CPG.pdf` (S), pages 1 to 5: stages, binding rules, schema, outputs, pass test.
2. `Gradient_Handbook (1).pdf` (H), sections 2 to 13: contract, data format, judging, techniques, hand-in.
3. `data/SCHEMA.md` once agreed with the other team and signed off by the mentor (open conventions only).
4. `ShelfGuard_PRD.md` (PRD): proposed design. It never overrides S or H.
5. `agentic-ai-15-challenges (1).pdf` (C): implementation guidance.

`Kiro_ShelfGuard_Start.md` is the kickoff brief: gap matrix, spec, and the order of work.

When the PRD disagrees with S or H, follow S or H and log the conflict in `docs/shelfguard/conflicts.md`.
Where every source is silent, log an open question for the mentor. Never invent a financial rule.

Labels used across all steering files:
- **[MANDATORY]**: S or H states it, and it is part of the gate or the pass test.
- **[PROPOSED]**: PRD or team design. It may change, with the reason recorded in the decision note.
- **[CONFIG]**: an input setting (usecase.yaml, meta.json params or .env). Never hard-coded.
- **[OPEN]**: needs agreement in SCHEMA.md and mentor sign-off.

## Business problem [MANDATORY context]
Retailers short-pay a brand's invoices and cite promotion fees for end-cap displays, shelf placement and
price cuts. Finance matches each deduction to the signed agreement and to field proof by hand, across
several systems. That takes weeks, so most invalid deductions are written off.

ShelfGuard checks each deduction against the agreement (including amendments) and against proof that the
promotion ran: visits and sales. It files an evidence pack to dispute the ones that were not earned.

The fictional world [PROPOSED] is the manufacturer NutriVale and retailers such as MetroBasket. Use no real
companies, people, logos or purchased data.

## Users
| User | Status | Job |
|---|---|---|
| Deductions analyst (commercial finance) | MANDATORY (S) | Works the exception queue. Reviews auto-filed and would-file cases. Tracks the ledger |
| Key account manager | MANDATORY (S) | Owns the retailer relationship. Uses the evidence to discuss with the retailer, never to blame it automatically |
| Field executive | PROPOSED | Records visits. Makes no financial decision |
| Engineering / AI owner | PROPOSED | Watches run status, cost, fallbacks and data quality |

## Use case type: Process Automation [MANDATORY]
- The use case runs unattended within limits and has an exception queue.
- There is **no approval step**. The analyst queue is an exception route.
- There are no external sends, no production integrations and no real money movement.

## Scope [MANDATORY: six stages, in order]
1. Load deductions, visits and sales into the raw, clean and KPI layers, including weekly sales during each
   promotion.
2. Read the promotion agreements, including amendments.
3. Match each deduction to its agreement or agreements.
4. Check the proof. An agent works this stage, using the finding rules: finding, reason and disputable
   amount, with cited evidence.
5. File the dispute: write the evidence pack and auto-file within the limits. Everything else goes to the
   analyst.
6. Track outcomes in a ledger of disputes filed, amounts and status.

## After the pass test only [MANDATORY ordering, PROPOSED content]
These are the statement's optional extensions and the PRD's additions. They score only through existing
criteria.
- From the statement: vision-checked displays, extend-and-reorder proposals, distributor claims.
- From the PRD: finance and KAM dashboards, a compliance and sales quadrant, field-coverage alerts,
  near-real-time replay, settlement simulation.
- Keep every one of these out of the judge-facing pipeline (`make eval`).

## Business value and KPIs
- **[MANDATORY] Judged**: pass-test lines P1 to P5 (see research-evaluation.md), plus cost, runtime and
  model calls per run.
- **[PROPOSED] Reported**: total deductions and INR, the valid count, the invalid and partial count with
  disputable INR, the auto-filed count and INR, the analyst count with known disputable INR, the unresolved
  gross INR, and cost per correctly filed case.
- **Honesty rules**: a filed dispute is **not** recovered cash. Report settlement or recovery only from
  explicit synthetic outcome events. A would-file in dry run is not a filing. Missing proof is not proof of
  failure. Make no ROI claim without a measured baseline: manual handling time is "not measured" until a
  trial measures it.

## Scoring we optimise for [MANDATORY, H section 11]
- **Gate**: make check, make eval and make demo pass, required techniques are present, at least 2 optional
  techniques are proven, and only synthetic data is in the repo.
- **Points**: Reusable in ROIzor 30, Research 25, Agentic engineering 20 (4 per proven technique, up to 4
  techniques, plus 4 for self-check and stopping), Result 15, Demo and team 10.
- Prefer portability to unseen data (both teams' generators, fresh seeds) over accuracy on our own data.
