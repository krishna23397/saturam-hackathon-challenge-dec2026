# 06 Dispute automation: tasks

- [ ] 6.1 `build_evidence_pack` block, manifest, tests. Req DA-R1.
- [ ] 6.2 `verify_evidence` block: the S p4 rules per reason; tests with a passing and a failing pack per
  reason. Req DA-R2.
- [ ] 6.3 `file_disputes` block: routing guard, outbox writes, dry run, idempotency, conflict, audit; tests at
  ₹2,00,000 and ₹2,00,001, valid → none, no_agreement / insufficient → analyst, escalated → analyst.
  Req DA-R3.
- [ ] 6.4 `track_outcomes` block: ledger and buckets; recovered only from outcome events. Req DA-R4.
- [ ] 6.5 `usecase/pipeline.py`, `research/eval.py` (results.json + scorecard), `make eval` / `make demo`;
  test: 600 records in the exact shape, nothing in the outbox in dry run, scoring equals the pass-test lines.
  Req DA-R5, DA-R6.
