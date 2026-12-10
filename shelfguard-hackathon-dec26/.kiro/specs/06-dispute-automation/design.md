# 06 Dispute automation: design

| ID | Decision | Why |
|---|---|---|
| D6-1 | Four blocks: `build_evidence_pack` → `verify_evidence` → `file_disputes` → `track_outcomes` | Each is reusable (any claim-dispute use case) and testable alone |
| D6-2 | Routing is re-derived in `file_disputes` from finding, amount, limit, evidence check and upstream analyst flags; it can only keep or downgrade a route to `analyst` | One final guard; a model or an earlier bug can never upgrade a case to auto-filing |
| D6-3 | Payload has no timestamps; idempotency key = sha256 of the canonical payload; the contract outbox refuses a different payload under the same name | Re-running a filing is a no-op (H §8) |
| D6-4 | Outcome events are an optional input table (`clean.dispute_outcomes`); without them recovered stays 0 | Never fabricate recovery (DF-R8.3, GR01) |
| D6-5 | `usecase/pipeline.py` runs every block in order with injected context; `research/eval.py` writes results.json and the scorecard | The runner is outside blocks; blocks stay contract-clean |
| D6-6 | Settings come from `usecase/config/*.yaml` and `meta.json` params (`auto_file_limit_inr`) | No hard-coded limit (H §4) |
