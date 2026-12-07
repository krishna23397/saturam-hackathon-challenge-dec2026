# Safe cloud deployment: Desk on Azure VM `krishna-hack26`

Target: Ubuntu 24.04 LTS, Standard B2as v2 (2 vCPU, 8 GB), East US zone 1, resource group `krishna-hack26`
(the company subscription; we did not create resource groups: our account is not allowed to, which is correct
least privilege). Deploy and hardening steps are scripted so they can be re-run (`deploy/azure/`).
"Verified" below means a command on the VM printed the result into the deploy log; anything else says so.

## 1. Identity and access
| Practice | How | Status |
|---|---|---|
| SSH key login only (ed25519), no passwords | `PasswordAuthentication no`, `KbdInteractiveAuthentication no` in `/etc/ssh/sshd_config.d/60-desk-hardening.conf` | Verified (`sshd -T`) |
| No root login | `PermitRootLogin no` (it was `without-password` before hardening) | Applied; check: `sudo sshd -T \| grep permitrootlogin` |
| Only the app user may log in; few attempts | `AllowUsers azureuser`, `MaxAuthTries 3` | Applied |
| Brute-force protection | fail2ban on sshd | Applied |
| Private key never leaves the owner's machine | key created locally, mode 600; only the public key was pasted into Azure | Verified |
| Least privilege in Azure | our user could not create a resource group (AuthorizationFailed): we deploy only into the assigned group | Observed |

## 2. Network
| Practice | How | Status |
|---|---|---|
| Deny all inbound except SSH | host firewall `ufw default deny incoming; allow OpenSSH` (it was inactive before) | Applied |
| No app port exposed to the internet | the app has no listener; the worker only talks outbound to Azure OpenAI | By design |
| Restrict SSH source IPs in the Azure NSG | Portal → Networking → inbound rule 22 → source = office IP | **Owner action, not verified by us** |
| Generated code has no network | CH10 sandbox: network namespace with no interfaces | Tested (CH10, CH14) |

## 3. Secrets
| Practice | How | Status |
|---|---|---|
| Secrets never in git, release packages or prompts | `.env` gitignored; the release is a `git archive`, checked for `bursar/`, `.env`, `memory/` before upload | Verified by the script |
| Secret file readable only by the app user | `install -m 600`; the upload copy is shredded | Applied |
| Secret values never printed | the deploy log contains no values | By design |
| Secrets unreachable from generated code | the sandbox has an empty environment and no `.env` | Tested (CH14) |
| Azure Key Vault + managed identity | not done | **Not done** |

## 4. Patching and supply chain
| Practice | How | Status |
|---|---|---|
| Security updates applied automatically | `unattended-upgrades`, daily | Applied |
| Pinned dependencies | the VM installs the exact `pip freeze` of the tested dev environment (torch from the PyTorch CPU index) | Applied |
| Third-party MCP server pinned | filesystem server 2.4.1 (CH08) | Done |
| Only tested commits are released | regression + DoD gate before every tag; eval and red-team gates in `deploy/azure/deploy.sh` and CI | Done |

## 5. Runtime
| Practice | How | Status |
|---|---|---|
| App runs as a normal user, not root | systemd `User=azureuser` | Applied |
| Service sandboxing | `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=full` | Applied |
| Self-healing worker | `Restart=always`; the workflow resumes from saved state (CH11 kill drill) | Applied |
| One-step rollback | each release in `~/desk-releases/<commit>`; `~/desk` is a symlink: point it back and restart | Applied |
| Mock side effects only | refunds and cancellations go to a ledger file; the seed database is never written | Done |
| PII kept out of traces | redaction on every span (CH13, CH14) | Tested |

## 6. Not done (stated)
Azure Key Vault and managed identity; NSG source-IP restriction (owner action); Azure Backup or disk snapshots;
Defender for Cloud and log shipping to Azure Monitor; customer-managed disk encryption keys; a private endpoint for
Azure OpenAI; a TLS-terminated web front end (no UI is exposed, by choice).
