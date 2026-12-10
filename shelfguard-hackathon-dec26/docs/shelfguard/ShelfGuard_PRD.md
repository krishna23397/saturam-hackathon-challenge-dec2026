# ShelfGuard | Product requirements and engineering blueprint
**Version 1.0 · 9 December 2026 · Proposed baseline for Kiro · Gradient ROIzor, statement 3**

## 1. Product mandate
Build an evidence-driven reconciliation engine that connects trade promotion commitments, retailer deductions, field execution and POS sales, determines whether money was earned, and prepares a defensible dispute without manual intervention within the prescribed limit. Use fictional CPG manufacturer NutriVale and fictional retailers, including MetroBasket. No real company data, people, logos or purchased datasets. The primary product is deduction recovery; prevention and promotion intelligence are secondary, read-only enhancements after the core passes. Never claim money is recovered merely because a dispute is filed.

### 1.1 Authority and scope
Priority: Statement 3 CPG pp.1–5 (S); Gradient Handbook sections 3–13 (H); mentor-approved shared data/SCHEMA.md for open conventions; this PRD for design choices; Agentic AI 15 Challenges (C) for implementation guidance. Binding requirements cannot be changed by configuration or AI. Where sources are silent, log an open question and obtain mentor agreement rather than invent a financial rule. No approval gate for eligible automatic filings. No external sends. No production integrations or real money movement. No scripts are being implemented by this PRD.

### 1.2 Success and scoring
H §11: reusable engineering 30, research 25, agentic engineering 20 (four measured optional techniques ×4 plus up to 4 for agent self-check/stop), results 15, demo/team 10. Gate: make check, eval, demo, required techniques, at least two proven optional techniques, synthetic-only. Aim for four optional techniques with measured ablations, not four untested features. Prioritize portability to unseen datasets over own-generator accuracy.

## 2. Users and business outcomes
| Persona | Job | Product experience |
|---|---|---|
| Deductions analyst, commercial finance | Reconcile retailer short payments; investigate exceptions; track filed claims | Three primary queues: auto-filed (or would-file in dry run), analyst review, valid/no action. Amounts, reason, evidence, agreement and amendment, timeline, age, status. |
| Key account manager (KAM) | Own commercial relationship and promotion performance for retailer accounts | Retailer scorecard, store/region/cluster drilldown, compliance vs contractual threshold, sales lift, evidence gaps, disputed amount, upcoming actions. Discuss evidence with retailer; not automatically blame them. |
| Field executive (proposed) | Visit stores and record observations | Agreement-driven form, actual observations, notes in Tamil or English, optional photo reference, coverage alerts. No financial decision. |
| Engineering/AI owner | Monitor reliability, model spend and data quality | Run status, lineage, quarantine, cost, latency, fallback, tests and scorecard. |

KPIs: total deductions and INR; valid count; invalid/partial count and disputable INR; auto-filed count and amount; analyst count and known disputable amount; unresolved amount (gross deduction, not known loss); settlement and recovered INR only if synthetic settlement event exists; manual handling time and cost measured in trial, not asserted. Separate simulated filing from actual local outbox write. Never equate disputed amount to collected cash.

## 3. Enterprise value and system gaps
TPM = Trade Promotion Management (plans, budgets, terms); ERP = Enterprise Resource Planning (invoices, receivables, short payments); POS = Point of Sale (actual sales transactions). Field applications capture execution. Existing systems may already have reconciliation and integrations; gaps below are product hypotheses, not verified vendor limitations. ShelfGuard is an overlay, not a replacement.

### 3.3 Seven practical data and operational problems
| Gap | Example | ShelfGuard response |
|---|---|---|
| 1. Fragmented identifiers | ERP reference lacks promo code | Retailer-scoped agreement resolution, graph, measured retrieval |
| 2. Unstructured and changing terms | Amendment changes fee | Typed extraction, field-level precedence, cited terms |
| 3. Inconsistent field evidence | Checkbox true, note says no display | Preserve original, one-way negative override, multilingual tests |
| 4. Incomplete monitoring | Only 3 of 10 stores visited | Coverage KPI and analyst exception; proactive visit alert |
| 5. Execution and stock issues | Display missing or stock unavailable | Separate mechanic and stock rates; investigate ownership |
| 6. Financial leakage and manual work | Duplicate claim, fee above contract | Ordered deterministic rules, evidence pack and controlled filing |
| 7. Fragmented sales and outcomes | High sales despite poor compliance | Weekly POS KPI, KAM quadrant, dispute ledger and follow-up |

Potential responsibility is diagnostic only: missing visits may be brand field monitoring; missing display or price may be retailer execution; stockouts may be brand, distributor or retailer; bad notes may be collection quality. Do not assign contractual liability from these signals. Missing proof is not proof of failure. Financial outcome remains the statement's rule result.

## 4. Synthetic data architecture
Two independent entry paths: (A) our generator creates raw simulated source events and exports prescribed files; (B) evaluation ingests any other team's prescribed files directly as raw, without needing our optional source events. Both feed identical clean/KPI logic. Never require private fields, tags, raw form metadata or a prebuilt graph. All data is reproducible from seed; no LLM calls in make data, no manual edits. Use seeded fictional names and integer paise or Decimal for currency; open rounding conventions need shared schema approval.

### 4.1 Simulate six source systems
| Source | Bronze/raw examples (proposed) | Binding export |
|---|---|---|
| MDM | retailer/store/product JSON snapshots, IDs, region and cluster | retailers.csv, stores.csv, products.csv |
| TPM | structured authoring terms, signed-text templates, amendment events | agreements/Axxx.md and Axxx_amend_n.md |
| Field app | JSON form submissions with observed time, ingest time, answers, notes, optional synthetic photo metadata | visits.csv |
| Retailer finance/ERP | invoice reference, short-payment event, claim amount, cited stores, messy reference | deductions.csv |
| Retail POS | daily transaction lines with store/product/date/units/price | sales_weekly.csv |
| Dispute management | generated investigation events and simulated settlement events for demo only | optional dispute ledger; never a finding input |

Also generate meta.json and isolated _key/answer_key.json. Bronze metadata may include source_event_id, event_time, ingestion_time, source name, batch ID, raw payload and hash. Keep authoring terms and generator truth inaccessible to runtime; only exported documents are agreement evidence. Optional invoice and settlement raw files are not binding. Store raw data outside judge-facing mandatory data or in clearly optional subfolder; do not commit generated files. No data purchase necessary or allowed for real customer data.

### 4.2 Chronological simulation
Generate master data first, then agreement terms, amendments, promotion execution and daily POS, monthly deductions, investigation and ledger. Example: July 25 agreement signed; Aug 1 promotion begins; Aug 5 display true; Aug 12 display false; Aug 19 display true but note says missing; Aug 31 close; Sep 5 short payment and investigation. For this example 1/3 visits shows display after override, so store fails if stock condition passes; overall finding still depends on coverage, other stores and higher-priority rules. Set meta.as_of_date after included events. Dates start/end at month boundaries. Normal deductions follow month close; intentionally outside-date and duplicate cases remain meaningful business exceptions, not dropped. Amendments replace stated terms for every period regardless of signing chronology; highest amendment number wins per field. Simulate late-arriving raw events using separate event/ingest time and deterministic replay; final judge snapshot is complete. Do not filter binding data by arrival timestamps or introduce new date restrictions.

Proposed demo: replay one simulated day per second or step, display watermark and late arrivals, recompute provisional coverage and compliance, then close month and ingest deduction. This is simulated near-real-time, not a live integration. Keep replay out of make eval; no sleeps. Daily POS patterns: baseline, promotional uplift, weak sales, stockout dips, post-promo decline, and high sales with low compliance. Use seeded variation, not fixed labels or perfect correlation. Sales never decide financial findings. Aggregate daily units by Monday week/store/product; proposed price = units-weighted transaction price, with explicit zero-unit convention subject to SCHEMA.md agreement. Include week boundaries and baseline windows; avoid attributing a straddling week to a month without documenting convention.

### 4.3 Binding schema (S pp.2–4; H §5)
| File | Count | Exact columns/content |
|---|---:|---|
| retailers.csv | 8 | retailer_id,name |
| stores.csv | 400 | store_id,retailer_id,region,cluster |
| products.csv | 150 | product_id,brand,category,list_price |
| agreements/<agreement_id>.md | 120 plus amendments | retailer, stores list or cluster, products, mechanic, start/end dates, monthly fee, compliance threshold %, agreed shelf share % when applicable, promo code |
| deductions.csv | 600 | deduction_id,retailer_id,invoice_id,date,period_start,period_end,amount,stores_cited,reference_text |
| visits.csv | >=3000 | visit_id,store_id,date,display_present,shelf_share_pct,promo_price_seen,out_of_stock,rep_notes |
| sales_weekly.csv | store × product × week | week,store_id,product_id,units,price |

UTF-8 CSV with header, comma separator, YYYY-MM-DD dates, Monday week date, YYYY-MM months, pipe-separated lists, true/false booleans, empty cell means no value. Mechanics exactly display, shelf_placement, price_cut. Percentages 0–100. Cluster globally unique across retailers and belongs to retailer. Agreement stores and matched deduction belong to same retailer. No two agreements cover same store in same month. meta.json: statement=3, seed, as_of_date, params.auto_file_limit_inr=200000. At least 180 of 600 deductions lack promo code (may still name agreement ID). IDs zero-padded for ordering. Extras only if agreed by both teams in SCHEMA.md and mentor signoff; never depend on unagreed extras.

### 4.4 Generator construction and checks
Construct a feasible store-month schedule before assigning claims. Use 120 agreements with sufficient distinct store-month slots for 600 deductions, including multi-month agreements and non-overlapping two-promotion cases. Allocate region/cluster/store/product relationships, thresholds and fees, then plan visits to satisfy exact outcomes. Generate valid cases first with sufficient coverage, compliant stores and amount <= fee; reserve unique agreement-set/month combinations to prevent accidental duplicates. Create intentional duplicate pairs with earlier date or lower ID tie-break; named outside-date claims; named wrong-store claims (same retailer); below-compliance visits; over-fee claims; no-match references with no fallback; insufficient coverage. Recompute independent oracle for every record using ordered rules and verify intended counts. Do not use runtime matcher as sole oracle. Validate text against authoring terms using independent template checks; committed template variants only, seed varies wording and terms, no model call during generation. Verify amendment field precedence and all reference relationships. Fail generation with actionable diagnostics if constraints fail; never silently change labels.

| Finding | Exact count | Amount |
|---|---:|---|
| invalid / duplicate | 20 | full |
| invalid / outside_dates | 20 | full |
| invalid / wrong_stores | 20 | full |
| invalid / below_compliance | 20 | full |
| partial / over_fee | 40 | excess |
| no_agreement | 15 | 0 |
| insufficient_evidence | 10 | 0 |
| valid | 455 | 0 |

At least 96 of 120 invalid/partial cases have disputable amount <=200000 (80% is eligibility, not train/test split; remaining at most 24 may exceed limit). At least two tags each: duplicate, two_promotions, missing_visits, notes_contradict, amended. Tags overlap; tagged invalid cases count within their existing planted group; valid tagged cases remain within 455. Include threshold boundaries, conflicting rules, amendment precedence, same-day duplicate IDs, exact fee and exact limit. Tags only in answer key, never runtime. Generate >=3000 visits with unique IDs, some missing notes and mechanic values; never turn missing observations into positive evidence. Keep ordinary valid rows action-free. Generator <10 minutes. Test multiple seeds, no hardcoded IDs, names or labels.

## 5. Bronze, Silver and Gold data engineering
Bronze = immutable raw files/events, preserve text and all business duplicates. Silver = typed, checked, joined tables and effective agreement terms with provenance. Gold = KPI tables and reconciliation outputs. H §7 requires raw/clean/KPI; medallion names are proposed aliases. No arbitrary outlier filtering, imputing fees/thresholds, deleting missing visits, or deduplicating financial claims. Preserve source IDs and raw values. Only normalize format without changing meaning.

| Dataset | Silver checks | Gold measures |
|---|---|---|
| MDM | unique IDs, foreign keys, cluster ownership | stores per retailer/region/cluster |
| Agreements | required terms, mechanic enum, date boundaries, store ownership, percentages, amendments and source quotes | effective fee, threshold, contracted stores |
| Deductions | ID uniqueness, parse INR, period boundaries, retailer/store links, preserve reference | amount, matching status, finding and route |
| Visits | valid date/store, boolean parsing, share 0–100, original notes and effective mechanic flag | unique visited stores, visit counts, mechanic rate, stockout rate, compliance |
| Sales | Monday week, store/product keys, numeric units/price | weekly promotion sales and optional baseline lift |
| Ledger | idempotent case identity, route/status and amount | filed vs pending vs settled |

### 5.1 Data quarantine and quality
Quarantine means preserve original row/document, log source ID, field, validation failure, severity, affected deduction IDs and remediation status. Do not silently drop a deduction: keep all 600 outputs. Missing mandatory base terms (fee, threshold, dates, mechanic, stores, product, promo code) are generator defects in binding data; regenerate/fix before official eval. Demonstrate malformed documents only in a separate robustness dataset, not the 600 official cases. An amendment need not restate unchanged fields; only malformed stated changes or unresolved effective terms are defects. Missing rep notes and allowed empty mechanic values are not defects. Business duplicate deductions, outside-date claims and wrong-store claims are findings, not technical quarantine. For undecidable cases route analyst, preserve reason in separate diagnostic field/ledger; agree allowed finding encoding with mentor rather than invent enum. No default zero fee or threshold. Quarantine dashboard: affected retailer, missing field, source document, impacted count/INR, status. No edits to signed evidence; corrections versioned.

### 5.2 Field form and language
Form resolves store/date to applicable agreement, displays product(s), mechanic and specific requirement. Record actual display yes/no/not observed; actual shelf share numeric; promotional price seen yes/no/not observed; stockout yes/no; free notes. Export true/false or allowed empty observation; do not conflate unanswered with false. Capture raw optional agreement/product/rep IDs and photo metadata only in demo. Binding visits lack product/ agreement ID; match by store and period. Multi-product stock aggregation and missing stockout convention require mentor agreement; do not invent. Shelf share measurement by facings is optional raw-form convention, not binding.

Examples (synthetic): “display not put”, “normal price only”, “price illa”, “display irukku” (positive), “காட்சி அமைக்கவில்லை” (display not installed), “சலுகை விலை இல்லை” (no promotional price), “வழக்கமான விலை தான்” (regular price only). Keep original Tamil Unicode and optional translated interpretation with provenance. Use explicit negative notes to override only true display/price checkbox; never upgrade false, never override shelf share or stock. Ambiguous notes do not justify an invented negative; use agent or analyst if unresolved. Test negation, mixed language, positive and unrelated notes. No new financial rules. OCR/photo vision is optional after pass tests, not needed for core; no image-based override of binding findings.

## 6. Binding reconciliation logic (S p.2)
### 6.1 Effective agreements and matching
Extract typed terms with exact quotes and source file IDs. Resolve amendments per field, highest numbered wins, all periods. Resolve store list or cluster. Match every explicitly named agreement ID or promo code within same retailer; do not reject explicit matches for wrong stores or dates. If no named reference, find same-retailer agreement containing every cited store and amended dates covering the entire month. Explicit unknown reference with no matching agreement is no_agreement, not fallback. Planted no_agreement also has no fallback. Mixed known/unknown identifiers, ambiguous multiple fallback candidates, reference token grammar and empty cited stores are open conventions for mentor; never let fuzzy similarity override binding semantics. Match set, not first candidate. Fuzzy/model retrieval proposes candidates; deterministic validation decides. Preserve evidence and matching method.

### 6.2 Rule precedence (first applicable wins)
| Order | Condition | Finding / reason | Disputable amount |
|---:|---|---|---:|
| 1 | no agreement | no_agreement / empty | 0 |
| 2 | same matched agreement set and month as earlier deduction | invalid / duplicate | full |
| 3 | month outside effective dates | invalid / outside_dates | full |
| 4 | cited stores outside effective agreement stores | invalid / wrong_stores | full |
| 5 | fewer than half contracted stores visited | insufficient_evidence / empty | 0 |
| 6 | compliance rate below agreed threshold | invalid / below_compliance | full |
| 7 | deduction exceeds monthly fee | partial / over_fee | deduction minus fee |
| else | no rule applies | valid / empty | 0 |

Earlier duplicate determined by date then lower zero-padded deduction_id, independent of input order. Compare complete agreement set and period, not invoice ID, amount or retailer name alone. Build duplicate index after matching all deductions. Example fee 100000, deduction 140000, threshold 80%, actual 60% with sufficient evidence: rule 6 wins, dispute 140000, not 40000. If duplicate and outside dates, rule 2 wins. Do not cap full dispute at fee. Use exact arithmetic, no premature rounding.

### 6.3 Compliance mathematics
Only visits during deduction month to agreement stores. Coverage = distinct visited agreement stores / contracted stores. If <50%, analyst; exactly 50% passes. Per visited store: mechanic success count / all its visits >50% AND stockout true count / all its visits <=50%. Mechanic success: display_present true for display; shelf_share_pct >= agreed share for shelf_placement; promo_price_seen true for price_cut. Empty mechanic observation fails that visit. Negative notes override true display/price only. Exactly half mechanic visits fails; exactly half stockout passes. Agreement compliance = complying stores / visited stores; compare against contractual threshold, equality passes. Never average visit percentages across stores or require all three mechanics. Example 10 contracted, 6 visited, 4 compliant => coverage 60%, compliance 66.67%; threshold 80% fails. Out-of-stock rate is fraction of visits, not inventory percentage. Sales lift supporting only.

Two promotions: matched set of both, fee sum, cited stores against union; dates, coverage and compliance separately per agreement. Evaluate rule precedence globally across both: if either outside dates, rule 3 wins even if other below compliance. No averaging compliance, no double counting visits, no partial split by agreement unless explicitly prescribed (not prescribed).

### 6.4 Routing and evidence
Invalid/partial and amount <=200000 with verified evidence => auto_filed. Over limit, no_agreement, insufficient evidence or undecidable => analyst. Valid => none. No approval step. All auto filings cite every matched base agreement plus deciding amendment where applicable; duplicate cites earlier deduction; outside_dates/wrong_stores/over_fee cites deciding agreement/amendment; below_compliance cites at least one visit within month to noncompliant store. Include original quote and source ID; verify source exists and supports claim, not just ID existence. Add supporting coverage calculations and stock/notes evidence. No fabricated citations. Evidence pack includes deduction, terms, timeline, finding, calculation, route and provenance. Local outbox only when explicit non-dry-run. Idempotency by deduction ID and dataset/run namespace; retries cannot duplicate filing. Ledger records status, amount and route; dry run records would-file, no outbox. Analyst queue is exception, not approval.

## 7. Reusable functional blocks (H §4)
One typed entry function per block, typed input/output/settings, manifest and behavioral tests. Inject datastore, graph, model and outbox via contract. No direct DB/network/model clients, env reads, other block imports or agent frameworks inside blocks. No modifications to contract/. Usecase YAML connects outputs; helpers local to block, copy or merge shared logic with decision note per handbook. All dry-run and audit records include reads/writes/model calls/cost/decisions. Proposed split, verify actual starter signatures before implementing.

| Block | Input → output | Reuse beyond CPG |
|---|---|---|
| ingest_validate | source files → raw/clean tables, quality issues | any reconciliation |
| extract_terms | agreement text → typed terms, quotes, errors | contracts, policies |
| resolve_amendments | terms + amendments → effective terms | versioned contracts |
| build_graph | clean entities + effective terms → graph | entity relationships |
| compute_kpis | visits, sales, terms → coverage/compliance/sales KPI | field audits |
| match_records | deductions, terms, graph → matched sets, diagnostics | invoice/contract matching |
| investigate_proof | matched sets, KPI, ledger → finding, amount, evidence | claims validation |
| prepare_evidence | finding + source records → verified evidence pack | audit reporting |
| controlled_file | pack + limit + dry-run → route, action record | controlled automation |
| track_outcomes | action records → ledger/status | claims and billing |

Stage 1 loads raw/clean and base weekly sales KPIs; agreement-specific weekly sales and compliance after extraction. Preserve six required stages in dependency order; document supporting graph/KPI substeps. Manifests specify when to use/not use, data required, writes, approval false for this case, settings and limits. Tests fake model offline; deterministic functions pure where possible. Graph built from binding files: retailer→store, store→cluster/region, agreement→retailer/store/product, deduction→agreement after match, visit→store, sales→store/product/week. Graph tool must actually be used by agent, with trace. Do not require graph.json from data. No graph-based invented rules.

## 8. Agentic engineering and governance
Rule-first investigation for every deduction; clear cases use deterministic checks, unclear cases invoke bounded tool-calling agent at proof stage. Agent reads effective terms, deduction ledger, visits, sales, graph; tools return typed, scoped evidence. Agent proposes finding and citations; deterministic engine independently verifies rule order, amount, evidence and route. Stop on verified result or analyst with reason. Never give model write/outbox tool directly; controlled filing block owns action. On failure/timeouts use verified rule fallback or analyst, never stop entire run.

Proposed initial settings (tune via measurements, not handbook limits): max 6 steps/case, 2 structured repair attempts, 8000 total tokens/case, 60s wall time/case, max 20 agent cases/run, configurable USD budget from allowance, 2 retries for transient provider errors with backoff; repeated identical tool call stops. Global eval deadline <30min, reserve time for export; report cap hits. Model adapter only; use existing .env endpoints via starter config, never commit secrets or put keys in prompts. Default provider temperature unchanged. TPM here may also mean tokens per minute: track provider RPM/TPM, bounded concurrency, rate-limit backoff, actual usage, avoid retry storms. Trade Promotion Management is separate meaning of TPM. No assumption about endpoint quotas or prices; confirm actual allowance.

Pre-tool hook validates schema, scope, read-only permissions and budget; post-tool hook records result IDs, latency and errors; on-stop hook checks evidence and arithmetic. Untrusted document/notes cannot change instructions. Deny _key access, external network/write, arbitrary filesystem, out-of-limit actions and cross-retailer tool calls. Structured output validation and repair with error feedback; if repair fails, exception. Keep context small by fetching relevant rows, pagination and summaries with IDs. Trace run_id, deduction_id, block, model, input/output tokens, cost USD, latency, steps, tool names, errors, fallback and stop reason. No hidden chain-of-thought logging; concise evidence-backed decision rationale. runs/spend.csv per handbook; pricing from configured model rates. Show cost per 600 and per correctly filed case, p50/p95 latency, agent invocation rate, repair/cap counts. Cache only safe versioned extraction results within allowed interfaces; no cross-seed truth leakage.

### 8.1 Required and optional techniques
Required: validated/repaired structured output (C3); labelled comparison (C5); tool loop with stop conditions (C6–7); graph tool and raw/clean/KPI; process automation limits/exception queue; scorecard (C13). Recommended four optional scored techniques: hybrid search + reranking (C5), permissions/hooks (C10), tracing cost/latency (C13), injection guardrails (C14). Each needs with/without experiment on same data. Other optional techniques (MCP, memory, durable workflow, orchestrator/subagents, model split) defer unless core passes and time permits; no extra points beyond four. Course C15 informs future deployment, not requirement to build service now.

| Technique | With/without experiment | Measure |
|---|---|---|
| Hybrid retrieval | keyword/dense baseline vs fusion + rerank, same references and rule verifier | recall@k, exact set accuracy, cost, latency |
| Permissions/hooks | controlled fake unsafe tool attempts without/with policy gate | blocked/attempted, benign success |
| Tracing | baseline run vs trace-informed optimization (e.g. cache extraction, reduce repeated fetch) | measured cost/time delta and accuracy retained |
| Injection guardrails | isolated dry-run adversarial suite, without/with untrusted-content and privilege separation | attack success rate, benign pass rate |

Use 30+ synthetic attacks if feasible per C14, including note instructing approve all, agreement text asking to read _key, forged citation, amount override and external send. Baseline unsafe experiments only in fake sandbox, never real side effects. Report negative or neutral results honestly. Research comparison itself does not count as optional technique.

## 9. Research and evaluation plan
Question: exact keys vs fuzzy scoring vs model reading reference text. Compare all three on identical 600 records and blind 100, same extracted terms and same downstream rules. A: exact ID/promo code + binding fallback. B: fuzzy lexical candidate scoring with retailer scope and binding verifier. C: model extracts referenced identifiers from text and selects candidates, then binding verifier. Include unknown IDs, missing promo codes, two references, messy spacing, overlapping names, amendments. Measure exact agreement set accuracy on all 600 (including empty), separately 585 with agreements, false matches/no-match, precision/recall if useful, cost, latency, downstream finding/reason/amount/route error. Isolate matching errors by comparing downstream results with oracle matches in research-only harness; no oracle input to runtime. Separate extraction errors, matching errors, rule errors and evidence errors. Run model comparison 2–3 times, report spread; fresh seeds, other team's mentor-provided dataset, no tuning on final judge seeds. Select cheapest robust method based on measured numbers; proposed exact-first hybrid escalation is hypothesis, not conclusion.

Hand-label 100: assign labellers raw deductions, agreement docs and visits without _key; record deduction_id, independently matched agreement_ids, relevant negative note contradictions and source IDs, uncertainty. Lock labels before reveal; compare generator labels, adjudicate disagreement with evidence, fix generator/template if wrong, report disagreement rate and both datasets' metrics. Do not use labels as runtime lookup. Include representative difficult cases without leaking tags to labellers.

| Method | Exact set accuracy 600 | Accuracy 100 | Wrong downstream findings | USD | Seconds |
|---|---|---|---|---|---|
| Exact + fallback | TBD | TBD | TBD | TBD | TBD |
| Fuzzy | TBD | TBD | TBD | TBD | TBD |
| Model | TBD | TBD | TBD | TBD | TBD |

No invented results. Scorecard includes seed, model/config version, counts, denominators, ablations, cap hits, failures, runtime and cost. Decision note 1–2 pages with question, methods, measured results, decision, failures. Regression tests for rule boundaries, all tags, missing key, shuffled input, alternate names, provider timeout, malformed structured output, evidence support and dry-run no writes.

## 10. Output contract and pass tests
make eval DATA_DIR=dir writes research/results.json, no human input, no outbox. With missing _key still writes results and skips scoring. Runner exports via usecase.yaml results entry. Envelope: statement=3, records.deductions array of all 600, cost_usd, runtime_s, model_calls, complete, errors. On step failure retain earlier outputs and mark incomplete per handbook. Target complete true. Each record: deduction_id, agreement_ids list, finding, reason, disputable_amount, route, evidence list {source,id,quote}. Evidence source deductions/visits/stores/agreements; agreement ID filename without .md. Example:
```json
{"deduction_id":"D002","agreement_ids":["A001"],"finding":"invalid","reason":"duplicate","disputable_amount":100000,"route":"auto_filed","evidence":[{"source":"agreements","id":"A001","quote":"Monthly fee INR 100000"},{"source":"deductions","id":"D001","quote":"Earlier claim for same agreement and period"}]}
```
Example illustrative; actual quotes must be exact source text or null per handbook, not fabricated summaries. Answer key envelope statement,seed,records.deductions with deduction_id,agreement_ids,finding,reason,disputable_amount,tags; valid/no_agreement/insufficient_evidence reason empty and amount 0. ID_FIELDS deduction_id, list comparison as sets. Scorer only reads _key; runtime cannot. Use separate diagnostics for unresolved cases without changing binding enum; mentor confirm representation.

| Judge pass test | Minimum for 600 | Proposed internal target |
|---|---|---|
| Exact agreement set on deductions with agreement | >=90%, 527/585 | >=97% |
| Correct finding + reason + amount within 1% on 120 invalid/partial | >=85%, 102/120 | >=95% |
| Correct auto filing / all 120 invalid/partial | >=60%, 72/120 | >=75% (subject to eligible cases) |
| Valid auto-filed | 0 | 0 |
| Every auto filing has existing supporting evidence | 100% | 100% |

Targets are goals, not measured results. Do not change denominators to eligible-only. Test amounts at limit and just above, coverage exactly half, mechanic exactly half, stock exactly half, threshold equality, notes negative/positive, two agreements with different failing rules, highest amendment per field. Judge scores fresh seeds from both generators and averages; own score not proof of generalization.

## 11. Product views and enterprise differentiators (after core passes)
Finance dashboard: total count/amount, filed/would-file, analyst, valid/no action; breakdown by reason, retailer, age, evidence quality; case detail with original deduction, effective terms and amendments, timeline, visit matrix, calculation, citations, route and ledger. Analyst filters no agreement, insufficient evidence, over limit and unresolved; export local report or local outbox alert only. No email sends. Track filed, under review, accepted/rejected/settled only from explicit synthetic outcome events; never fabricate settlement.

KAM dashboard: retailer and region/cluster/store drilldown, coverage and compliance, threshold, weekly sales and baseline lift, risk, missing mandatory agreement terms from quality view, commercial discussion evidence. Region = broad geographic area (e.g. South); cluster = group of stores within retailer (e.g. R001-BLR-East), globally unique. Financial deductions may span regions: show distinct case counts and linked regions, not duplicated INR totals. For additive totals use multi-region bucket unless agreed allocation method; any optional allocation explicitly illustrative, never affects dispute amount. Store-level compliance and sales aggregate independently. Show good/bad promotion based on contract compliance, good/bad sales based on disclosed baseline or configured analytical threshold, unknown where evidence/baseline missing. No new finding rule. Four quadrants: high compliance/high sales (candidate success), high compliance/low sales (review commercial effectiveness), low compliance/high sales (execution gap despite sales), low compliance/low sales (investigate). Do not infer causality. Retailer performance uses per-agreement/month results and explicit denominators; no arbitrary composite score. Weekly sales chart with baseline and promotion period; show units and optional revenue with documented price convention.

Field monitoring alert: coverage <50% so far; remaining unique visits = max(0, ceil(contracted/2) - visited). Promotion execution alert: provisional compliance below agreement threshold; show noncompliant stores and stock/notes drivers. Provisional as-of data, not final findings. Alerts are read-only/local, never trigger disputes before deduction. Agreement quality view identifies missing effective terms in separate malformed demo fixture. Store clustering/unsupervised ML optional only if meaningful measured value; existing cluster is business grouping, not ML. No geographic coordinates in binding data, use region/cluster charts rather than invented maps.

## 12. Configuration and engineering standards
Parameterize model selection, token/step/cost budgets, retrieval top-k, timeout, concurrency, analytical thresholds and demo replay speed. Binding 200000 comes from meta params and must equal statement; 50% coverage, strict >50% mechanic, <=50% stock, rule order, enums and amendment precedence cannot be user-adjusted in evaluation. Agreement-specific fee/threshold/share come from effective documents, not dashboard sliders. Any enterprise sandbox what-if separate from official outputs. Python >=3.11, uv, typed Python, lint/format/type checks, offline fake-model tests, contract/manifest checks. No direct model SDK inside blocks; no secrets in git; no external actions. Use versioned settings/prompts, deterministic sorting, immutable raw, idempotent writes, error handling, reproducible seeds. No agent frameworks inside blocks; demo/ may use framework. All eight members contribute a block/test/eval change and explain it.

## 13. Kiro execution plan (remaining time: Dec 9–11)
Inspect actual repo first; do not assume current progress. Handbook original milestones day1 schema/generator, day2 labels/block design, day3 first eval/demo and midpoint, day4 agent/limits, day5 ablations, day6 fresh seeds/decision note, day7 final tag. If behind, recover gate before enhancements. Suggested parallel owners: generator/chronology; data quality/KPI; extraction/amendments; matching/research; proof/rules; agent/guardrails; filing/evidence/ledger; evaluation/demo. All coordinate schema and integration. Dec 9: verify core, blind labels and rule tests; Dec 10: fresh seeds, ablations, fixes, evidence and scorecard; Dec 11: fresh clone, commands, decision note, video, final tag by announced cutoff. UI only after gate. No changes after final tag.

Repository: contract/ unchanged; blocks/<name>/{block.py,manifest.yaml,test_block.py}; data/generate.py, SCHEMA.md, templates/; graph/; usecase/usecase.yaml; research/eval.py, hand labels, results.json, scorecard.md, decision_note.md; demo/; .env.example. Run make setup; make sample-data/sample-demo/sample-eval; make check; make data SEED=n OUT=dir; make eval DATA_DIR=dir; make demo DATA_DIR=dir. Use actual starter README for flags; non-dry-run demo local outbox only. Final tag `final`, five-minute recorded video, live 10 minutes +5 Q&A. Demo: 1 minute problem; show chronological raw-to-gold lineage; one auto filing and one exception; KAM monitoring if ready; research and cost; one failure and fix. Show no real money movement. Measure ROI as scenario: incremental collected recovery (not filed) + measured labor capacity value - operating cost; distinguish capacity from cash savings, disclose assumptions and implementation cost.

## 14. Open decisions / mentor checks
Confirm shared SCHEMA.md, actual starter contract, mixed known/unknown named references, multiple fallback candidates, empty cited stores, missing stockout convention, multi-product observation convention, weekly price and month boundary KPI convention, undecidable finding encoding, multilingual interoperability if other team expects it, endpoint quota/pricing and actual cutoff. No invented financial rule. Prior section 3.3 is reconstructed from requested gaps; no separate earlier PRD was supplied here. Current repo, model endpoints, data and actual scores not inspected or verified. This is a requirements baseline, not a claim of implementation or passing evaluation.

## 15. Source references
S: Statement_3_CPG(1).pdf, pp.1–5, stages, binding rules, schema, generator, results and pass tests. H: Gradient_Handbook (1)(1).pdf, §§2–13, contract, data, scoring, techniques and delivery. C: agentic-ai-15-challenges (1).pdf, challenges 3,5–7,10,13–15, structured output, retrieval, tools, loop, harness, observability, security and production guidance. User-provided screenshots and business requirements inform proposed raw source simulation, field form, KAM/finance dashboards and chronology. Handbook and statement take precedence over course examples.
