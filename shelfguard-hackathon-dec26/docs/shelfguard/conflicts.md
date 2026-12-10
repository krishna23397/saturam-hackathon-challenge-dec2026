# Conflicts: PRD versus the official documents

Precedence: Statement 3 (S), then the Gradient handbook (H), then the mentor-signed `data/SCHEMA.md`,
then `ShelfGuard_PRD.md` (P). When P conflicts with S or H, we follow S or H. Found in the read-only
assessment on 9 Dec.

| # | PRD says | Official position | Severity | How we follow the official documents | Status |
|---|---|---|---|---|---|
| C1 | Hybrid search with reranking for matching is one of the four techniques (P §8.1) | H §7: the research comparison is not a technique, and matching methods are S's research question | High | Deferred. Permissions and hooks, injection tests, tracing and the model split come first. Ask the mentor | open (mentor) |
| C2 | Auto-file only with **verified** evidence (P §6.4) | S defines `auto_filed` by finding and amount. Undecided cases go to the analyst | Low | Allowed: a failed evidence check counts as undecided and goes to the analyst. Watch that P3 (correct auto-filings ÷ 120) is not lost to an over-strict checker | accepted |
| C3 | Notes in Tamil and mixed language (P §5.2) | Judges run each team's system on both teams' generators | Medium | All four languages are generated, with a switch limiting **decisive** notes to languages agreed in `SCHEMA.md` (spec 01 DF-R6.5) | open (other team) |
| C4 | Six simulated source systems, JSON raw events, ingest times (P §4.1–4.2) | Judges' data has only the prescribed files. Extras need agreement in SCHEMA.md | Medium | Raw source events live **outside** DATA_DIR. The system reads prescribed files only (spec 02 DE-R9) | resolved by design |
| C5 | Settlement events, dashboards, field persona, replay demo (P §2, §11) | Optional extensions only after the pass test, scoring only through existing criteria | Low | Deferred until after the pass test. Dispute events are truth-bearing and never input (spec 01 DF-R8) | resolved by design |
| C6 | Cites "Gradient_Handbook (1)(1).pdf" and "Statement_3_CPG(1).pdf" | Two handbook versions exist (5 Dec and 8 Dec) | Medium | We use the 8 Dec copy, `docs/shelfguard/Gradient_Handbook (1).pdf`. Confirm with the mentor | open (mentor) |
| C7 | Kickoff note: steering should reference the PRD, not copy it | The user asked for ten focused steering files | Low | Binding rules are written into steering. Link to the source documents with `#[[file:...]]` when convenient | accepted |
| C8 | Eight members with parallel owners (P §13) | H: teams of 8, everyone builds | Info | Confirm the actual team size | open (user) |
