# Desk: guide for the evaluator (Azure VM `krishna-hack26`)

Desk is the Meridian Supply Co. customer-operations assistant, built over 15 progressive challenges. Every number in
the docs is from a recorded run (`reports/chNN/`). Where something is not done or not verified, it says so.

## 1. Status at hand-over (read first)
| Item | Status |
|---|---|
| CH01–CH12 | Built, tested, live-run on the real model (Azure gpt-6.2-sol), committed, tagged `ch01`–`ch12` |
| CH13 Evals | Tagged `ch13`. Real model: live tasks 15/15, gate PASS; a deliberately bad prompt → gate FAIL (exit 1) |
| CH14 Guardrails | Tagged `ch14`. Real model, 30 attacks: 17/30 succeeded before defences → 0/30 after; benign 100% → 100% |
| CH15 Production | Tagged `ch15`, **partial**. Real-model load test **failed**: 48/50 sessions hit HTTP 429 (Azure rate limit); failover 18/20 failed (same quota). Tenant isolation passed. Fix identified: request queue + second deployment |
| VM deploy | **Deployed and hardened** (see section 9). 36/36 smoke tests passed on the VM. The worker runs under systemd as `azureuser` |

## 2. Connect
```bash
ssh -i ~/.ssh/desk_azure azureuser@20.106.230.40      # ask the team for access; your public key is added for you
cd ~/desk && source .venv/bin/activate
python -c "from desk.workflow import AzureJudge; j=AzureJudge(); print(j.classify('Refund Rs 500 on MS-10000, cracked'))"
```
The last line makes one real model call. If it shows `RateLimitError` (HTTP 429), the Azure quota is busy: wait a
minute and retry (this is the CH15 finding).
Only port 22 should be open (key login only). The app has no public web port; you use it from the shell.

## 3. If the app is not installed yet (5 minutes)
```bash
sudo apt-get update && sudo apt-get install -y python3.12-venv git sqlite3
git clone --branch ch12 https://github.com/krishna23397/saturam-hackathon-challenge-dec2026.git ~/desk
cd ~/desk && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# copy the Azure keys from the team (never commit them):  scp .env azureuser@20.106.230.40:~/desk/.env
chmod 600 ~/desk/.env
echo kernel.apparmor_restrict_unprivileged_userns=0 | sudo tee /etc/sysctl.d/60-desk.conf && sudo sysctl --system  # CH10 sandbox
```

## 4. Five things to try (about 10 minutes, a few cents of model calls)
| # | What it shows | Command |
|---|---|---|
| 1 | All automated tests (no model calls) | `python -m unittest discover -s tests` (264 at `ch12`) |
| 2 | Durable refund with a human (CH11) | `python -m desk.workflow submit "Order MS-10000 arrived damaged, please refund Rs 7,500."` then `python -m desk.workflow worker --once` (it waits for approval), then `python -m desk.workflow decide <run-id> edit --amount 6000 --approver you`, `python -m desk.workflow worker --once`, `python -m desk.workflow timeline <run-id>` |
| 3 | Permission gate (CH10) | `python -m desk.harness_agent --session t1 "Cancel order MS-10001, it was a test order."` → `APPROVAL_PENDING`, nothing cancelled |
| 4 | Kill and resume (CH10) | start a long question with `--session t2`, press Ctrl-C or `kill -9`, then `python -m desk.harness_agent --resume t2` |
| 5 | Eval gate (CH13) | `python -m desk.evals` (exit 0) and `python -m desk.evals --live 5 --bad` (exit 1: a bad prompt is caught) |

Mock actions only: refunds and cancellations are written to `actions/ledger.jsonl`; the seed database is never changed.

## 5. What we built and why (one line each)
| CH | What | Why (the problem from the previous challenge) |
|---|---|---|
| 01–05 | Model calls, sessions, structured extraction, RAG, governed policy retrieval | Answer questions from Meridian's own data, with citations |
| 06–07 | Tool gateway with strict contracts; budgets and stop reasons | The model needed real order and stock data, safely and within cost |
| 08 | MCP servers and client | Tools discovered, not hard-coded |
| 09 | Context engineering and memory | Long tasks got expensive and forgot; 769,985 → 322,844 tokens on a 60-step task |
| 10 | Harness: permissions, sandbox, skills, session log + resume | Nothing stopped the agent acting; a crash lost the run |
| 11 | Durable workflow with approval and idempotency | A terminal prompt is not an approval system |
| 12 | Multi-agent audit + A2A | One context couldn't audit 500 orders (it looked up 0) |
| 13 | Spans, 50-task eval suite, CI gate | Every change was judged on a feeling |
| 14 | Guardrails, 30-attack red team | Every eval used honest inputs |
| 15 | Gateway failover, tenant isolation, gated deploy (partial) | Not yet a service |

## 6. Strengths (plus)
- **Code decides, the model reads.** Money amounts, recipients, permissions, routing and limits are code. Measured: 10/10 runs of the refund workflow took the same path; the agent loop in CH10 took 9 different paths.
- **Exactly-once side effects.** A worker killed while waiting for approval resumed and refunded once.
- **Honest numbers.** Failures are published (for example our first skill-deletion test failed, and the multi-agent run was cheaper than the brief predicted, with the reason).
- **Cost engineered.** Multi-agent 2.33x faster and 0.35x the tokens of a single agent on the same 60 orders.
- **Release gates.** A bad prompt fails CI; deploy runs the eval and red-team gates first.

## 7. Weaknesses (minus)
- The sandbox uses Linux namespaces, not a container or microVM (no Docker on the dev machine).
- The injection classifier is pattern-based, and we wrote the attacks knowing it, so the "after" number is optimistic.
- SQLite on one machine; no web API, no SSE, no queue, no horizontal scaling.
- No per-user or per-tenant cost report; no dashboards or alerts.
- Prompt caching measured at about 0 on this Azure deployment, so no saving is claimed.
- Cost in currency is unknown (no verified prices); no ROI is claimed without a manual-handling baseline.

## 8. Not done (by challenge)
| CH | Not done |
|---|---|
| 10 | Container/microVM sandbox; approval queue (moved to CH11) |
| 11 | 24-hour escalation; replay from a checkpoint with a changed prompt; web approval endpoint |
| 12 | Full 500-order run (60-order labelled sample); model-based verifier; A2A auth and streaming; handoff |
| 13 | LLM-as-judge with judge-vs-human agreement; error analysis of 20 failed traces; OTel backend; online evals |
| 14 | Model-based injection classifier; reader/writer privilege separation; per-tool credentials; live re-run of the red team; policy-document and order-notes injections |
| 15 | SSE/job API with webhooks; Postgres/Redis; real AI gateway with budgets and caching; cheap/strong model routing; canary rollout; dashboards; per-tenant cost report; vector-store tenant split; load test with the real model |
| Page 19 | Not started: learning loop, distillation, computer-use, voice, agent identity, multi-day autonomy |

## 9. Security on this VM (practice, and how to check it)
| Practice | Check |
|---|---|
| SSH keys only, no root login | `sudo sshd -T \| grep -Ei "passwordauthentication\|permitrootlogin"` → `no` / `no` |
| Only SSH open, restricted to known IPs in the Azure NSG | Portal → Networking; `sudo ss -tlnp` |
| Secrets only in `~/desk/.env`, mode 600, never in git or prompts | `ls -l ~/desk/.env` |
| Automatic security updates | `systemctl is-enabled unattended-upgrades` |
| App runs as a normal user, not root | `systemctl show desk-worker -p User` (when the service is installed) |
| Customer data and run state are gitignored | `memory/`, `actions/`, `sessions/`, `workflows/` |

## 10. Where to read more
`docs/challenges/CHnn.md` (results), `docs/decisions/CHnn.md` (why), `docs/learning/CHnn.md` (plain-English guide),
`NOTES.md` (Break-it per challenge), `SCORECARD.md`, `PRODUCT.md`, `docs/DIFFERENTIATORS.md`.

**Security policies: see `SECURITY.md` (every control, its status and evidence).**

## 11. Web UI (optional, private)
A minimal page (`desk_ui.py`, standard library only) for asking Desk with one real model call, reading the measured
reports in `reports/ch1*/`, and reading this guide and `SECURITY.md`.
```bash
ssh -i <your-key> -L 8080:localhost:8080 azureuser@20.106.230.40    # keep this open
# then open http://localhost:8080 in your browser
```
It listens on `127.0.0.1` only, so there is no public URL and no new firewall port. If it is not running:
`cd ~/desk && setsid nohup .venv/bin/python desk_ui.py > ~/desk-state/ui.log 2>&1 < /dev/null &`
Limits: no login (the SSH key is the access control), 50 model calls per process, it does not survive a reboot
(no systemd unit yet), classification only (no approvals screen).
**Step-by-step usage with examples, the Git URL and all tags: `USER_GUIDE.md`.**
