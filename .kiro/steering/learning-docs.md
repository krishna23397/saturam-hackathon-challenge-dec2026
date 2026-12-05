---
inclusion: manual
---

# Learning guide template (use with `#learning-docs`)

Modelled on the product owner's `Challenge_06_Learning_Guide.docx`. Each completed challenge gets a complete
learning guide in **plain language** for a reader who is new to the topic. Source of truth: `docs/learning/CHnn.md`
(markdown, versioned in git). Also produce `docs/learning/CHnn_Learning_Guide.docx` with the same content.
Only real, run numbers; unmeasured things are labelled "not measured". Examples are for learning, not commands to run.

## Title block
- `# NN  <Challenge name in plain words>` (for example "01  Controlled tool execution")
- `CHALLENGE NN  |  Complete learning guide  |  <Month Year>`
- `Desk: Trusted Agentic AI for Enterprise Customer Operations`

## Chapters (numbered 02, 03, ... under the title; adapt the concept chapters to the challenge)
1. **The big idea**, **Why CHnn follows CH(nn-1)** (a table: customer need -> capability), **How to study this guide**
   (read, explain aloud, find the named file) and a one-line *learning outcome*.
2. **Concept chapters** (typically 3 or 4). For each term, a small heading "What is X?" with an everyday explanation,
   then how it works in Desk with a real worked example. Use small tables for lists of tools, controls or options.
   End each chapter with: `Read: <files>. Product lesson: <one sentence>.`
3. **Deterministic versus probabilistic** engineering: what plain code decides, what the model decides, with real numbers.
4. **Orchestration, grounding and errors**: how the pieces are coordinated, what happens when something fails.
5. **Evaluation: technical versus business quality**: an experiment or ablation with a results table, and what it does
   NOT prove. Include the semantic defect found, if any.
6. **Continuous improvement case study**: one real defect: how it was found, root cause, fix, regression tests, before/after.
7. **Observability, AI FinOps and measured KPIs**: what is logged, a table of measured results (tests, live requests,
   tokens, cost: unknown without verified rates), business versus evaluation usage.
8. **Break-it: why CH(nn+1) is necessary**: the experiments run for real; a table of target versus achieved; the lesson.
9. **Product Owner revision and interview questions**: 6 to 8 questions each with a one-line answer, ending with
   "Is Desk production-ready?" answered honestly.
10. **Repository map and learning checklist**: a table of files with what to study; self-assessment questions;
    a **Release and scope** note (tag, what this guide is based on, what is illustrative versus measured).

## Companion documents (same completion step)
- `docs/challenges/CHnn.md`: outcome, architecture (Mermaid), measured evidence, Break-it results, limitations.
- `docs/decisions/CHnn.md`: each decision, the alternatives rejected, and why.
- A scorecard entry in SCORECARD.md and a product-owner entry in PRODUCT.md.
