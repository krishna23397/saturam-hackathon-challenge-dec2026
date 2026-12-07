# Desk: user guide (Azure VM krishna-hack26, 20.106.230.40)

Desk is the Meridian Supply Co. customer-operations assistant, built over 15 challenges.

## Releases
- Git repository: https://github.com/krishna23397/saturam-hackathon-challenge-dec2026
- Get any release: `git clone https://github.com/krishna23397/saturam-hackathon-challenge-dec2026 && git checkout <tag>`
- Running on this VM: release `ch15` (`~/desk`, rollback copies in `~/desk-releases/`)

| Tag | Commit | What | Browse |
|---|---|---|---|
| `ch01` | `16b7d58` | CH01: Implement dual-provider LLM CLI with FinOps, resilience and evaluation evidence | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch01 |
| `ch01-docs-v1` | `0eba790` | CH01: Add product README and evidence-based engineering scorecard | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch01-docs-v1 |
| `ch02` | `10f48ba` | CH02: Implement streaming conversations, context engineering, persistent memory and KPI reporting | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch02 |
| `ch03` | `4164929` | CH03: Implement structured extraction, AI evaluation, bounded repair and FinOps dashboards | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch03 |
| `ch04` | `cf91acd` | CH04: Evidence-grounded RAG with retrieval evaluation and product KPIs | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch04 |
| `ch05` | `d8d2d75` | CH05: Governed RAG with adaptive retrieval, evaluator calibration and AI FinOps | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch05 |
| `ch06` | `b9520a9` | CH06: Controlled tool execution, semantic quality engineering and AI FinOps | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch06 |
| `ch07` | `4c7d8cb` | CH07: Governed autonomous agents, business evaluation, KPI evidence and product documentation | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch07 |
| `ch07-final` | `4c7d8cb` | CH07: Governed autonomous agents, business evaluation, KPI evidence and product documentation | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch07-final |
| `ch08` | `faac915` | CH08: MCP server, scoped HTTP auth, tool discovery, third-party server, Break-it evidence and docs | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch08 |
| `ch09` | `e17005c` | CH09: context engineering and memory - tool search, compaction, result hygiene, notes, customer memory, 429 retry | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch09 |
| `ch09-breakit` | `7aac296` | CH09: brief gap review - Break-it runs, prompt caching measured, courier memory test, memory update | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch09-breakit |
| `ch10` | `cd89eea` | CH10: harness (permissions, hooks, sandbox, skills, AGENTS.md, sessions + resume, self-verification) | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch10 |
| `ch11` | `dc2ac84` | CH11: durable refund workflow with a human in the loop | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch11 |
| `ch12` | `e5e34ec` | CH12: multi-agent audit (orchestrator, subagents, blackboard, verifier, A2A) | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch12 |
| `ch13` | `b17f1ba` | CH13: evals and observability (50-task suite, CI gate, spans) | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch13 |
| `ch14` | `23fe4c1` | CH14: security and guardrails (threat model, 30-attack red team, layered defences) | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch14 |
| `ch15` | `8ea360b` | CH15: production capstone (partial): hardened Azure VM deploy, gateway failover, tenant isolation | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026/tree/ch15 |
| `main` | `e5c589a` | latest docs (security page, web UI, this guide) | https://github.com/krishna23397/saturam-hackathon-challenge-dec2026 |

## 1. Get ready (every session)
```bash
ssh -i ~/.ssh/desk_azure azureuser@20.106.230.40
cd ~/desk && source .venv/bin/activate
```

## 2. Check it works (one real model call)
```bash
python -c "from desk.workflow import AzureJudge; j=AzureJudge(); print(j.classify('Refund Rs 500 on MS-10000, cracked'))"
```
Expected (seen on this VM after deploy):
```
{'intent': 'refund', 'order_id': 'MS-10000', 'amount': 500, 'reason': 'Item cracked'} 135 tokens
```
`RateLimitError` (HTTP 429) means the Azure quota is busy: wait a minute and retry (the CH15 finding).

## 3. Run the tests (no model calls, about 2 minutes)
```bash
python -m unittest discover -s tests
```
273/273 passed at `ch15` on the dev machine; 36/36 smoke tests passed on this VM.

## 4. Refund with human approval (CH11)
```bash
python -m desk.workflow submit "Order MS-10000 arrived damaged, please refund Rs 7,500."
# prints a run id, e.g. wf-1234
python -m desk.workflow worker --once                                   # pauses: waiting for approval
python -m desk.workflow decide wf-1234 edit --amount 6000 --approver you
python -m desk.workflow worker --once                                   # refunds Rs 6,000 exactly once
python -m desk.workflow timeline wf-1234                                # every step in order
```
Other decisions: `decide <run-id> approve --approver you` or `decide <run-id> reject --approver you`.

## 5. Permission gate (CH10)
```bash
python -m desk.harness_agent --session t1 "Cancel order MS-10001, it was a test order."
```
Expected: `APPROVAL_PENDING`; nothing is cancelled.

## 6. Kill and resume (CH10)
```bash
python -m desk.harness_agent --session t2 "Which open orders for MS-10000's customer are delayed, and why?"
# press Ctrl-C while it runs, then:
python -m desk.harness_agent --resume t2
```

## 7. Release gate (CH13)
```bash
python -m desk.evals                 # exit 0: gate passes
python -m desk.evals --live 5 --bad  # exit 1: a deliberately bad prompt is caught
echo $?
```

## 8. Web page (optional, private, no public URL)
On the VM:
```bash
cd ~/desk && setsid nohup .venv/bin/python desk_ui.py > ~/desk-state/ui.log 2>&1 < /dev/null &
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/      # expect 200
```
From your laptop:
```bash
ssh -i ~/.ssh/desk_azure -L 8080:localhost:8080 azureuser@20.106.230.40   # keep open
# browse to http://localhost:8080
```
Ask Desk (real model, capped at 50 calls), view the CH13-CH15 reports, read the guide and the security policies.
Not verified on the VM at hand-over: start it and check for 200 as above.

## 9. Where things are
| What | Where |
|---|---|
| Refunds/cancels (mock only; seed database never changed) | `actions/ledger.jsonl` |
| Measured reports | `reports/ch13/`, `reports/ch14/`, `reports/ch15/` |
| Security policies | `SECURITY.md` |
| Evaluator guide (strengths, weaknesses, not done per challenge) | `EVALUATOR_GUIDE.md` |
| VM hardening details | `docs/CLOUD_SECURITY.md` |
| Per challenge: results / decisions / plain-English guide | `docs/challenges/`, `docs/decisions/`, `docs/learning/` |
| Break-it experiments, scorecard, product view | `NOTES.md`, `SCORECARD.md`, `PRODUCT.md` |
| Tags and commits (this page, also `TAGS.txt`) | section "Releases" above |

## 10. Check the VM security yourself
```bash
sudo sshd -T | grep -Ei "passwordauthentication|permitrootlogin"   # no / no
sudo ufw status                                                     # active, OpenSSH only
sudo ss -tlnp                                                       # only :22 public
ls -l ~/desk/.env                                                   # -rw------- azureuser
systemctl show desk-worker -p User                                  # User=azureuser
```

## 11. Known limits
- 48/50 concurrent sessions hit HTTP 429 in the CH15 load test (no request queue yet).
- The web page has no login (the SSH key is the access control) and does not restart after a reboot.
- Owner actions: restrict SSH to known IPs in the Azure NSG; never share `~/.ssh/desk_azure`.
- Full not-done list per challenge: `EVALUATOR_GUIDE.md` section 8.