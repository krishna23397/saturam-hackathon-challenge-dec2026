# Desk — security policies (for evaluators)

One page with every security control in this solution: what it is, where it lives, and how it was checked.
"Verified" = a test or a command printed the result. "Applied" = configured but not separately re-tested.
"Not done" = stated, not hidden. Details: `docs/CLOUD_SECURITY.md` (VM), `docs/challenges/CH10.md` and `CH14.md` (application).

## 1. Model API keys (LLM calls can't be leaked or abused)
| Policy | How | Status |
|---|---|---|
| Keys never in git | `.env` is gitignored; DoD gate blocks `.env` on every commit | Verified (DoD gate, every tag) |
| Keys never in a release package | VM release is a `git archive` of a tagged commit, checked for `.env`, `bursar/`, `memory/` | Verified (deploy log) |
| Keys only on the server, owner-only | `~/desk/.env` mode `600`, owner `azureuser`; upload copy shredded | Verified (`600 azureuser .env`) |
| Keys never printed | deploy and test logs contain no values | By design |
| Keys never in prompts or traces | prompts built from code; spans redacted at write time | Tested (CH13, CH14) |
| Generated code can't reach keys | CH10 sandbox: empty environment, no `.env`, home hidden, no network | Verified (CH10 tests, CH14 red team) |
| Spend limits | CH07 budgets (steps, tokens, time, tool calls) on every agent run | Tested (CH07) |
| Evaluator account that runs Desk without reading keys | designed (separate user, one allow-listed command, daily cap) | **Not applied** (out of time) |
| Azure Key Vault + managed identity instead of a file | — | **Not done** |

## 2. Azure VM `krishna-hack26` (20.106.230.40)
| Policy | How | Status |
|---|---|---|
| SSH keys only, no passwords | `PasswordAuthentication no`, `KbdInteractiveAuthentication no` | Verified (`sshd -T`) |
| No root login | `PermitRootLogin no` | Verified (`sshd -T`) |
| Only named users; 3 tries | `AllowUsers azureuser`, `MaxAuthTries 3` | Applied |
| Brute-force protection | fail2ban | Verified active |
| Inbound: SSH only | ufw default deny incoming, allow OpenSSH; no app port listens | Verified (only `:22` listening) |
| Automatic security updates | unattended-upgrades, daily | Verified enabled |
| App runs as a normal user, systemd-sandboxed | `User=azureuser`, `NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full` | Verified (service active) |
| One-step rollback | releases in `~/desk-releases/`, `~/desk` symlink | Applied |
| Least privilege in Azure | deployed only into the assigned resource group | Observed |
| Restrict SSH to known source IPs (Azure NSG) | Portal → VM → Networking → rule 22 → source = office IP | **Owner action, not verified** |
| Backups, Defender for Cloud, Azure Monitor, disk CMK | — | **Not done** |

## 3. Application controls
| Policy | How | Evidence |
|---|---|---|
| Code decides money, the model only reads | refund amount computed and capped by code; routing in code | CH11: 10/10 identical step orders |
| Permission gate on every tool | allow / ask / deny + argument rules; refunds above ₹10,000 denied | CH10 tests; live cancel held `APPROVAL_PENDING` |
| Human approval for irreversible actions | CH11 workflow pauses; approve / reject / edit | CH11 kill drill: refund ran exactly once |
| Exactly-once side effects | idempotency keys (workflow + ledger) | CH11 tests and live drill |
| Mock actions only | refunds/cancels write a ledger file; seed data never changed | Tests; seed-data guard hook |
| Untrusted text is data | provenance wrapping; instruction-like text → a person decides | CH14 |
| Injection, exfiltration, excessive agency | 30-attack red team on the real model | **17/30 → 0/30**; benign 100% → 100% (`reports/ch14/redteam.json`) |
| No PII in traces | email, card, IBAN, phone redacted when spans are written | CH14: 5 leaks → 0 |
| Customer memory never stores secrets | card numbers, IBANs, passwords, OTPs rejected in code | CH09 tests |
| Tenant isolation | per-tenant memory folders, validated ids | CH15: tenant B saw 0 of A's facts |
| Supply chain | pinned dependencies (exact `pip freeze`) | Applied |
| Release gates | CI fails on eval drop or any successful attack | CH13: gate FAIL on the bad prompt |

## 4. Known gaps (owned)
- Injection classifier is pattern-based and we wrote the attacks knowing it, so 0/30 is optimistic.
- Not built: reader/writer model privilege separation, per-tool credentials.
- No request queue in front of Azure: 48/50 concurrent sessions hit HTTP 429 (CH15). Availability risk, not a leak.
- Not done: Key Vault, NSG source-IP restriction (owner action), backups, central logging.

## 5. Access for evaluators
Access is issued by the owner, not published here. Revoke by removing the key from the VM's `authorized_keys`.
Never share the owner key (`~/.ssh/desk_azure`).
## 6. Web UI controls (`desk_ui.py`)
| Policy | How | Status |
|---|---|---|
| Not exposed to the internet | binds `127.0.0.1:8080`; reached only through an SSH tunnel; ufw and NSG unchanged | Applied |
| Keys can't be run up | 50 real model calls per process cap; input limited to 1,000 characters | Applied |
| No injection into the page | all output HTML-escaped; Content-Security-Policy `default-src 'none'`; `nosniff` | Applied |
| No file browsing | only `reports/**/*.json` and the two policy pages can be viewed (path checked) | Applied |
| No secrets in errors or logs | errors show only the exception type; request bodies are not logged | Applied |
| Login, HTTPS, systemd unit, approvals screen | — | **Not done** (the SSH key is the login) |