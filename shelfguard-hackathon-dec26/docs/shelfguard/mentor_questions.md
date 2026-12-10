# Questions for the mentor and the other Statement 3 team

Each question has the default we use until it is answered. Answers go into `data/SCHEMA.md` (layout
items, agreed with the other team) or here (judging items), with the date and who answered.

## For the mentor (rules and judging)
| # | Question | Our default | Where it matters | Answer |
|---|---|---|---|---|
| M1 | A reference that names one valid id or code and one unknown one: does it match the valid agreement, or is it no_agreement? | The generator never produces this case. The runtime routes it to the analyst | matching (spec 04) | |
| M2 | A reference that names nothing and fits two or more agreements: tie-break, or analyst? | Analyst. The generator never produces it (one store-month, one agreement) | matching | |
| M3 | An empty `stores_cited` | Treated as citing no stores. The generator never produces it | matching, findings | |
| M4 | How undecided cases are encoded: what `finding` and `reason` when route is `analyst` because we could not decide? | Pending. We will not invent a new finding value | output contract | |
| M5 | Threshold comparison and `disputable_amount` precision | Exact decimals. Rate below threshold means rate × 100 < threshold. Amounts in whole rupees | findings, scoring | |
| M6 | Does hybrid search with reranking for matching count as a scored technique? (conflict C1) | No. Deferred | technique choice | |
| M7 | Which handbook version is binding: 5 Dec or 8 Dec? (conflict C6) | 8 Dec | everything | |
| M8 | The exact hand-in cut-off time on 11 Dec, and our model allowance and prices | Not known | planning, cost | |
| M9 | `sales_weekly`: is "store × product × week" a full cross product, or just the grain? | The grain only. An assortment-based panel | generator size | |
| M10 | Visits carry no product: how should multi-product agreements be observed? | One visit observes the agreement's mechanic for the store | compliance | |
| M11 | A well-formed code one character away from a known code: an unknown reference (no_agreement) or a typo of the known code? | Unknown reference (SCHEMA.md P3–P4). Fuzzy and model readings are measured but never override it | matching (spec 03) | |
| M12 | Gaps in amendment numbers (only `_amend_1` and `_amend_3`) | Apply those present in numeric order, with a warning | amendments (spec 03) | |
| M13 | An agreement whose text omits a mandatory term: can deductions still match it? | Yes, by id or code; spec 04 routes them to the analyst because the finding needs the term | extraction, findings | |
| M14 | A reference naming the right retailer's agreement id in another team's format | Matched by the id when it is one of the retailer's agreements | matching | |
| M15 | Does a fuzzy or model reading of "names" conform, when the judges' answer key uses the other team's normalisation? | Exact keys stay the default for filing; fuzzy and model are measured for the research question | research, scoring | |

## For the other team (layout, to agree in `data/SCHEMA.md`)
| # | Item | Our proposal | Answer |
|---|---|---|---|
| T1 | `out_of_stock` is always `true`/`false`, never empty | Decided on our side (9 Dec) | |
| T2 | Languages allowed in **decisive** rep notes | English only for decisive notes, or all four (English, Tamil, mixed, broken English) if both systems read them | |
| T3 | Id and promo-code grammar | `R001`, `S0001`, `P0001`, `A001`, `D0001`, `V00001`; promo codes `NV-<retailer>-<yy>-<nnnn>` | |
| T4 | Reference grammar: a code is named when its letters and digits appear as consecutive tokens | As in spec 01 D1-3 | |
| T5 | Money format | Whole rupees, no separators, at most 2 decimals | |
| T6 | Weekly `price` convention and zero-unit weeks | Units-weighted average. Shelf price when units are 0 | |
| T7 | Week-to-month attribution for KPIs | Not used by findings. A week is "promo" if any day falls inside the dates | |
| T8 | Extra columns either team will produce | None planned | |
