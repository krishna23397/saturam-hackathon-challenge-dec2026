# Using Kiro for this project (plain-language guide)

Kiro has three ideas that work together. Think of building Desk as running a small team.

| Kiro feature | Everyday analogy | Where it lives in this repo | What it does here |
|---|---|---|---|
| **Steering** | The team handbook every new joiner reads | `.kiro/steering/*.md` | Standing rules Kiro follows in every chat |
| **Spec** | The project plan: what, how, who does what | `.kiro/specs/ch08-ch15/` | Requirements, design, task list |
| **Hooks** | Automatic reminders and checks | `.kiro/hooks/*.json` | Kiro reacts when something happens (a file is saved, a task ends) |

## 1. Steering: tell Kiro the rules once
Files in `.kiro/steering/`. Each file can load in a different way, set at the top of the file:

| Style | Header | Example here | When Kiro reads it |
|---|---|---|---|
| Always | (none) | `product.md`, `tech.md`, `golden-rules.md` | Every chat |
| By file | `inclusion: fileMatch` + `fileMatchPattern` | `mcp-conventions.md` (matches `desk/mcp_*.py`) | Only when you work on those files |
| Manual | `inclusion: manual` | `learning-docs.md` | Only when you type `#learning-docs` in chat |

**Try it:** open a chat and type `#learning-docs write the learning page for CH08`. Kiro pulls in the template.
**Edit rules** by editing the markdown. Add a rule every time Kiro repeats a mistake.

## 2. Spec-driven: plan before you build
Three files, always in this order:
1. `requirements.md`: what must be true when done (copied from the brief's Build and Done-when lists).
2. `design.md`: how we will build it, including the **reuse map** (which CH01 to CH07 code each challenge builds on).
3. `tasks.md`: small checkboxes. Work one task at a time.

**Try it:** open `tasks.md` in Kiro and click "Start task" on the next unchecked item, or say
"do task 5 of CH08". Kiro will ask for approval of changes, do the work, and tick the box only when the check passes.
**Why it helps a product owner:** you review the plan (cheap) before code is written (expensive), and the plan is the
audit trail of why each thing exists.

## 3. Hooks: let Kiro react automatically
Files in `.kiro/hooks/`. We created four:

| Hook | Trigger | What happens |
|---|---|---|
| Run regression after saving Desk code | You save a file in `desk/` or `production/` | Kiro runs all tests and reports the count |
| Orient at session start | A new chat starts | Kiro reads the task list and says what is next |
| Record measured evidence after each task | A spec task finishes | Kiro writes real results to NOTES.md |
| Protect seed data and secrets | Before Kiro writes or deletes a file | Kiro checks it is not touching seed data or `.env` |

Hooks start working from the next session (the "protect" hook already fired once while writing this guide).
To see or switch them off, open the **Agent Hooks** section in the Kiro explorer, or run the command palette
action **Open Kiro Hook UI**.

## 4. MCP: connecting Kiro to Desk itself (from CH08)
Our `meridian-ops` server is an MCP server. Kiro is an MCP client, so you can let Kiro use Desk's tools directly.
Add this to `.kiro/settings/mcp.json` in this project, then ask Kiro: "Use meridian-ops to look up order MS-10422".

```json
{
  "mcpServers": {
    "meridian-ops": {
      "command": "/home/dell-5520/saturam-hackathon-challenge-dec2026/.venv/bin/python",
      "args": ["-m", "desk.mcp_ops_server"],
      "cwd": "/home/dell-5520/saturam-hackathon-challenge-dec2026"
    }
  }
}
```
This is also the "works from an off-the-shelf client" check for CH08. We have not run it yet.

## A good working rhythm
1. Pick the next task in `tasks.md`.
2. Let Kiro read the spec and steering, then make the change.
3. The regression hook shows whether CH01 to CH07 still pass.
4. Ask for the learning page (`#learning-docs`) and read it: it is how you learn what was built.
5. Tag the challenge in git when its Done-when checks pass.
