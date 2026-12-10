# 03 Agreement intelligence: requirements

**Status:** draft for review. Design and tasks follow after approval. Nothing is implemented yet.
**Parent:** master spec R4 (stage 2: read agreements), R5 (stage 3: match deductions), R13 (block
contract), R6.7–R6.10 (structured output and repair).
**Depends on:**
- spec 02 clean layer: `clean.agreement_documents` (verbatim text, `doc_id`, `kind`, `base_id`, integer
  `amend_no`), `clean.stores` (clusters), `clean.deductions` (typed, with verbatim `_evidence_id`)
- the injected model interface in `contract/model.py` (`ModelClient`, `FakeModel`, `OfflineModel`)
**Feeds:**
- spec 02 `promotion_kpis`, which already consumes `clean.effective_terms` (interface fixed in spec 02)
- spec 04 (findings, agent, filing), which consumes `clean.deduction_matches`
- the research comparison (exact vs fuzzy vs model), which consumes one match table per strategy

**Sources:** S = `Statement_3_CPG.pdf`, H = `Gradient_Handbook (1).pdf`, P = `ShelfGuard_PRD.md`,
SCHEMA = `data/SCHEMA.md` (draft, pending sign-off).

**Labels:** [M] mandatory (S or H) · [P] proposed (PRD or team) · [C] configurable engineering setting ·
[O] open, recorded in `docs/shelfguard/mentor_questions.md`, never decided silently.

## Introduction
Stage 2 pulls the terms out of every agreement text, including amendments (S p1). Stage 3 matches each
messy deduction reference to its agreement or agreements (S p1–2). This spec builds both as reusable,
contract-compliant blocks:

| Block | Job | Reusable for |
|---|---|---|
| `extract_terms` | contract text → typed terms, each with a quote from its source document | any contract-reading use case |
| `resolve_amendments` | base terms + numbered amendments → effective terms with per-term provenance | any versioned-terms use case |
| `match_deductions` | messy reference + structured keys → matched agreement set, by a selectable strategy | any record-to-contract matching |

The research question (S p4) compares three matching strategies on all 600 deductions: exact keys, fuzzy
scoring and a model reading the reference text. Each strategy must be runnable on its own, on the same
inputs, with its cost recorded, so the comparison is fair.

## Principles (apply to every requirement)
1. **Binding rules are code, not settings.** The matching rules in S p2 are implemented once, in a
   deterministic resolver shared by all strategies. No setting, similarity score or model answer can
   change them (GR08).
2. **Strategies only read; the resolver decides.** A strategy's job is to say which of the retailer's
   agreement ids or promo codes the reference text names, and which unknown codes it names. The resolver
   then applies the binding rules to that reading.
3. **Every extracted value carries its evidence:** the source file (`A001` or `A001_amend_2`) and the
   verbatim quote it came from (S p4 evidence ids; H §5.3).
4. **Nothing is guessed.** A term that is missing, contradictory or unreadable is reported, not filled in.
   An open convention is routed to the analyst and recorded as a mentor question.
5. **Model output is untrusted.** It is validated against a schema and against the source text, repaired
   a bounded number of times, and otherwise discarded in favour of the rules path (GR06, H §6).
6. **Works on any team's files.** The judges run our system on the other team's data (H §6). Id formats,
   promo-code formats and document wording may differ from ours, so nothing depends on our generator's
   templates or id grammar.
7. **No new finding rules.** This spec never assigns a finding, reason, amount or route (that is spec 04).

---

## AI-R1 Term extraction (`extract_terms`)
**User story:** As the finding rules, I receive each agreement's terms as typed values, and I can show the
analyst the exact sentence each one came from.

1. [M] WHEN given `clean.agreement_documents` THEN the block SHALL extract, for each **base** document:
   retailer, stores (an explicit list **or** a cluster), products, mechanic, start date, end date, monthly
   fee, compliance threshold %, agreed shelf share % (for shelf_placement) and promo code. (S p3)
2. [M] For each **amendment** document it SHALL extract only the terms the amendment states: dates,
   stores (list or cluster), fee or threshold. The amendment number comes from the file name as an
   integer, so `_amend_10` follows `_amend_9`. (S p2, p3)
3. [M] Mechanic values SHALL be exactly `display`, `shelf_placement` or `price_cut`. Percentages SHALL be
   numbers from 0 to 100. Money SHALL be exact INR decimals. (S p3)
4. [P] Every extracted term SHALL carry **field-level evidence**: `doc_id` (file name without `.md`), the
   verbatim quote (the line or table row it came from) and its character span. The quote SHALL be an exact
   substring of the document text. This is checked in code, not trusted.
5. [P] The default path is **rules-based** and runs offline: label and cue-word matching, a set of written
   forms for dates (ISO, day-first numeric, day-month-year, month-day-year, ordinals, whole months),
   money (`INR`, `Rs.`, `₹`, Indian and Western digit grouping, lakh and crore) and percentages
   (`%`, `per cent`, `percent`). It SHALL NOT import the generator's renderer or parser (`data/`), so its
   accuracy on our documents is not inflated by sharing code with them.
6. [P] Id grammar is **configurable**, not hard-coded [C]: patterns for agreement ids, retailer ids, store
   ids, product ids, promo codes and clusters. Defaults come from SCHEMA.md (`A001`, `R001`, `S0001`,
   `P0001`, `NV-R001-26-0001`, `R001-BLR-East`). A judge-style set of patterns (for example `AG-0042`,
   `RT-1`, `ST-17`, `SKU-1`, `PC-42`) SHALL be testable by settings alone.
7. [P] An **optional model path** [C, off by default] SHALL extract the same fields as structured output
   through the injected `ModelClient`, with a JSON schema:
   - The reply SHALL be validated (pydantic) and every quote checked as an exact substring of the
     document.
   - On a validation failure the block SHALL send one repair request with the errors, up to
     `max_repairs` attempts [C, default 2].
   - When repairs are exhausted, or the model raises `ModelError` (including `ModelTimeout` and
     `ModelUnavailable`), the block SHALL fall back to the rules path for that document and record why.
     The run never stops. (H §6, master R6.7–R6.10)
   - Model calls, tokens, cost and repairs SHALL appear in the block record. A per-run call cap [C]
     applies.
8. [M] A mandatory term that cannot be read, or that is stated twice with different values, SHALL NOT be
   guessed. The document gets an error-severity quality issue naming the term, and the term is left empty.
   Deductions matched to that agreement are flagged so spec 04 routes them to the analyst.
9. [P] When both paths run (comparison mode [C]), the block SHALL record where the rules and model
   disagree, per document and per term, without choosing silently.

## AI-R2 Amendment resolution (`resolve_amendments`)
**User story:** As the finding rules, I see each agreement's terms as amended, and I can cite the file
whose term decides.

1. [M] Effective terms = the base terms, then each amendment in **ascending integer** number, one term at
   a time. An amendment replaces only the terms it states, for every period of the agreement. Where several
   amendments change the same term, the highest-numbered one wins. (S p2)
2. [M] Amendment signing or issue dates SHALL NOT change precedence: only the number counts. (S p2)
3. [M] A cluster (base or amended) SHALL expand to every store in `clean.stores` with that cluster. The
   cluster and all its stores SHALL belong to the agreement's retailer. (S p2–3)
4. [P] Each effective term SHALL carry **provenance**: the `doc_id` that set it (`A001` or
   `A001_amend_3`), plus the quote. Evidence for outside_dates, wrong_stores and over_fee must cite the
   file whose term decides (S p4), and spec 04 reads it from here.
5. [M] The output SHALL be `clean.effective_terms` in the interface spec 02 already consumes:
   `agreement_id`, `retailer_id`, `store_ids`, `product_ids`, `mechanic`, `start_date`, `end_date`,
   `monthly_fee`, `threshold_pct`, `agreed_share_pct`, `promo_code`, `provenance`. Extra fields
   (`cluster`, `base_*` values, `amendments`) are additive only.
6. [P] Quality issues, never silent fixes:
   - an amendment whose base agreement does not exist (error)
   - an amended date that does not start on the 1st or end on a month's last day (error, S p2)
   - a cluster with no stores, or stores of another retailer (error)
   - two agreements covering the same store in the same month after amendments (error; S p2 says it never
     happens)
   - gaps in amendment numbers (warning; see AI-R7 O-items)

## AI-R3 Binding matching rules (shared resolver, used by every strategy)
**User story:** As the deductions analyst, I can trust that every match follows the statement's matching
rule exactly, whichever strategy read the reference.

1. [M] **Retailer restriction:** only agreements of the deduction's own `retailer_id` are candidates. A
   code that belongs to another retailer's agreement is, for this deduction, an id or code "found in no
   agreement of its retailer". (S p2)
2. [M] **Explicit references:** a deduction matches **every** agreement its `reference_text` names, by
   agreement id or promo code. Naming the id and the promo code of the same agreement counts once. (S p2)
3. [M] **Multiple agreements:** when the text names two (or more) agreements, all are matched. The result
   is a set, compared as a set. (S p2, p4)
4. [M] **Unknown references:** a deduction that names an id or promo code found in no agreement of its
   retailer has **no agreement**. (S p2)
5. [M] **Fallback:** when the text names nothing, the deduction matches the agreement of the same retailer
   whose effective stores include **every** cited store and whose effective dates contain the period.
   (S p2)
6. [M] When it names nothing and fits nothing, it has no agreement. (S p2)
7. [O] Cases the statement leaves open are **not decided** by this block. They are marked
   `needs_analyst` with the reason, and spec 04 routes them to the analyst:
   - a text that names a known agreement **and** an unknown code (mentor question M1)
   - a fallback that fits two or more agreements (M2)
   - an empty `stores_cited` (M3)
8. [P] Every match result SHALL carry: `deduction_id`, `agreement_ids` (sorted), `basis` (`named`,
   `fallback`, `none` or `needs_analyst`), the named and unknown references found, the strategy used, and
   evidence (the deduction row, the quoted span of the reference, and each matched agreement's `doc_id`).
9. [M] The resolver SHALL be deterministic, typed and pure. Its only inputs are the reading, the
   deduction and the effective terms.

## AI-R4 Three matching strategies (research question, S p4)
**User story:** As the research team, I can run each strategy alone on the same 600 deductions and compare
accuracy, cost and the downstream effect on findings.

1. [M] The `match_deductions` block SHALL take `strategy` ∈ {`exact`, `fuzzy`, `model`} as a setting [C].
   All three SHALL produce the same output table shape, written to `clean.deduction_matches` (the chosen
   strategy) and, in comparison mode [C], to `kpi.match_<strategy>` for each strategy run.
2. **Exact keys** [P]: the reference grammar of SCHEMA.md P3–P4. Split the text into letter-and-digit
   tokens, upper-case them, and say a code is named when its compact form equals one token or several
   consecutive tokens joined. A run that fully matches a configured look-alike pattern but is not one of
   the retailer's codes is an unknown reference. Offline, no model, no cost.
3. **Fuzzy scoring** [P]: compares token runs with the retailer's ids and promo codes using a similarity
   score (for example normalised edit distance) above a threshold [C]. It also handles cases exact keys
   miss, such as the letter O for the digit 0 or a dropped separator. Bounds:
   - candidates are only the retailer's own agreements (AI-R3.1)
   - a well-formed code that exactly matches another existing code is never re-read as a neighbour
   - ties at the top score are not broken by guessing: the reading becomes "ambiguous" and the resolver
     marks the deduction `needs_analyst`
   - whether a well-formed but unknown code (for example one digit off) is an unknown reference or a typo
     of a known code is open (mentor question M11). The default follows SCHEMA.md P3–P4 and keeps it
     **unknown**, so no_agreement holds.
4. **Model-based interpretation** [P]: the injected model reads `reference_text` with a closed list of
   the retailer's agreement ids and promo codes, and returns structured output: `named` (ids from the
   list), `unknown_codes`, `names_nothing`, and a verbatim `quote` for every named or unknown item.
   - The reply is validated: named ids must be in the list, and quotes must be exact substrings of the
     reference. Failures get bounded repair attempts [C], then the strategy falls back to exact keys for
     that deduction and records the fallback.
   - The model never sees other retailers' agreements, never decides the fallback (AI-R3.5 is code), and
     its confidence is recorded but never used to accept a match.
   - A per-run call cap and a timeout [C] apply. A capped or failed call falls back to exact keys and is
     counted (H §6: report how many cases hit the cap).
5. [M] No strategy can override AI-R3: a similarity score or model confidence never adds an agreement of
   another retailer, never turns an unknown reference into a match, never drops a named agreement, and
   never bypasses the stores-and-dates test for the fallback.
6. [P] Each strategy run SHALL record its cost (model calls, tokens, cost in USD, or "unknown" if prices
   are not verified, GR05), runtime and fallback counts, so the comparison table can be built without
   rerunning it.
7. [P] Measurement support: given an answer key (only in eval, never in the run), a helper SHALL compute
   matching accuracy on all 600 (exact set equality of `agreement_ids`), the share of deductions with an
   agreement matched exactly (pass test ≥ 90%, S p4), and a confusion list by deduction id. Spec 04 adds
   how matching errors flow through to findings.

## AI-R5 Configuration (engineering only)
1. [C] Configurable: strategy; id and code patterns; look-alike patterns; fuzzy threshold and maximum
   edit distance; the model path on or off; `max_repairs`; per-run model call cap; timeouts; comparison
   mode.
2. [M] Not configurable: the retailer restriction, "named beats fallback", "all named agreements match",
   "unknown reference means no agreement", the fallback's stores-and-dates test, amendment precedence by
   number, and cluster expansion. Settings that would change these SHALL be rejected at validation.
3. [P] Settings come in through the block input, never from environment variables or hard-coded values
   (H §4).

## AI-R6 Contract, dependencies and tests
1. [M] Each block follows the contract: one function with typed input, output and settings; a manifest
   (what it does, when to use it and when not to, data needed, what it changes, approval needed: no);
   dry-run support; a record of reads, writes, model calls, cost and decisions. No block imports another
   block, a provider SDK, a database or HTTP client, or reads environment variables. Code both blocks
   need is copied into each (D2-6 precedent). (H §4)
2. [M] Models are reached only through the injected `ModelClient`. Tests use `FakeModel` and pass with no
   key. (H §4, §8)
3. [P] Behavioural tests SHALL cover at least:
   - **unseen templates:** hand-written documents in wording and layouts our generator never produces,
     including a judge-style id grammar (`AG-0042`, `RT-1`, `ST-17`, `PC-42`), prose with no labels, a
     table with different labels, Western digit grouping and crore, and day-first dates
   - **missing promo codes:** references naming only the agreement id, a free-text reference that falls
     back on stores and dates, and one that fits nothing
   - **amendments:** two amendments changing the same term (the highest wins), dates moved so an
     original month is now outside, a cluster replaced by a store list, amendments 1 to 10 (numeric
     order), and an amendment for an unknown agreement
   - **multiple agreements:** two named agreements (by id, by code, mixed), and naming the id and the
     code of one agreement (counted once)
   - **unknown references:** an unknown id, a retired code, a near-miss code, another retailer's code, a
     reference mixing known and unknown codes (`needs_analyst`), and a fallback fitting two agreements
     (`needs_analyst`)
   - **model path:** invalid JSON then valid JSON (repaired once), repairs exhausted (falls back), a quote
     not in the text (rejected), a named id outside the retailer's list (rejected), a timeout (falls back),
     and the call cap (counted)
   - **binding guards:** for each strategy, a case where its raw reading would break AI-R3 and the
     resolver's result still follows the rule
4. [P] Shared golden cases: the matching cases in `tests/golden_rules.json` (c02 to c04, c28 to c37, e01 to
   e03) SHALL pass through `match_deductions` with the exact strategy, giving the same `agreement_ids` as
   the oracle.
5. [P] On generated seeds 1 to 3, the exact strategy SHALL match at least 90% of deductions with an
   agreement exactly (pass test line 1). The result is measured and reported per strategy, not assumed.

## AI-R7 Ambiguities recorded for the mentor (not decided here)
Added to `docs/shelfguard/mentor_questions.md` with our default. Each default is chosen so the system
routes the case to the analyst or follows SCHEMA.md, and never invents a rule:

| # | Question | Default until answered |
|---|---|---|
| M1 | Names one known and one unknown code | `needs_analyst` (existing) |
| M2 | Names nothing and fits two or more agreements | `needs_analyst` (existing) |
| M3 | Empty `stores_cited` | `needs_analyst` (existing) |
| M11 | A well-formed code one character away from a known code: unknown reference (no_agreement) or a typo of the known code? | Unknown reference, per SCHEMA.md P3–P4 |
| M12 | Gaps in amendment numbers (for example `_amend_1` and `_amend_3` only) | Apply the ones present in numeric order, with a warning |
| M13 | An agreement whose text omits a mandatory term (for example no threshold): can deductions still be matched to it? | Matched by id or code as usual. Spec 04 routes them to the analyst because the finding needs the missing term |
| M14 | A reference naming an agreement id of the right retailer whose promo code belongs to another retailer's format | Matched by the id (the id is in the retailer's agreements) |
| M15 | Does a fuzzy or model reading of "names" count as conforming, when the other team's answer key uses their own normalisation? | Exact keys stay the default for filing; the others are measured |

## Out of scope
- Findings, amounts, routing and the evidence pack (spec 04).
- The knowledge graph (`build_graph`, master task 2.4), built with the agent's tools in spec 04.
- Changing SCHEMA.md conventions. Proposals go to the other team and the mentor.

## Acceptance summary
Spec 03 is done when:
- the three blocks pass the contract and manifest checks, with behavioural tests for every item in AI-R6.3
- on seeds 1 to 3, `effective_terms` equals the oracle's effective terms for every agreement, with
  provenance
- the exact strategy reproduces the oracle's `agreement_ids` on all 600 deductions per seed, and the
  fuzzy and model strategies are measured on the same data (model with `FakeModel` in tests, a real model
  only in eval)
- `make check` is green
