# Desk — Trusted Agentic AI for Enterprise Customer Operations

## Product Vision

Desk is an evolving AI-powered customer operations assistant
for Meridian Supply Co., a fictional B2B industrial supplier.

The objective is to improve customer experience, operational
efficiency and decision-making through reliable, secure,
cost-conscious and evidence-driven AI.

## Business Problems

- Repetitive customer inquiries.
- Manual order and delivery investigations.
- Difficulty accessing business policies.
- Inconsistent customer responses.
- Potential pricing and revenue leakage.
- Lack of visibility into AI quality and operating costs.

## Target Users

- Customer Operations Executives
- Customer Operations Managers
- Finance and Pricing Analysts
- Enterprise IT Administrators
- Head of Operations

## Product Roadmap

| Capability | Status |
|---|---|
| General AI assistance | Implemented |
| Dual-provider LLM integration | Implemented |
| AI FinOps instrumentation | Implemented |
| Controlled retries | Implemented |
| Conversation memory | Planned |
| Structured customer request processing | Planned |
| Policy-aware assistance | Planned |
| Order and inventory intelligence | Planned |
| Governed business automation | Planned |
| Revenue leakage detection | Planned |
| Production readiness | Planned |

## Synthetic Data Foundation

| Data Asset | Volume |
|---|---:|
| Products | 200 |
| Orders | 500 |
| Business policies | 15 |
| Customer emails | 30 |
| Intentional pricing anomalies | 10 |
| Automated data quality checks passed | 12/12 |

All business data is synthetic.

Intentional pricing anomalies provide known ground truth
for future revenue leakage detection experiments.

## Challenge 1 — One Call

Desk accepts a question through a command-line interface,
invokes a selected LLM and displays the response together
with engineering metrics.

### Architecture

    User
      |
    Desk CLI
      |
    Input Validation
      |
    Unified LLM Gateway
      |
      +-- AWS Bedrock / Claude Sonnet 5.5
      |
      +-- Azure AI / GPT-6.2-Sol
      |
    Response and Usage Metrics

Only one provider is invoked per normal request.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Application development |
| AWS Bedrock | Claude model access |
| Azure AI | GPT model access |
| Boto3 | AWS SDK |
| OpenAI SDK | Azure model integration |
| SQLite | Synthetic enterprise data |
| JSONL | Operational metrics |
| unittest | Automated testing |
| Git and GitHub | Version control |

No agent frameworks are used in Challenge 1.

## Getting Started

Create and activate a Python virtual environment:

    python -m venv .venv
    source .venv/bin/activate

Install dependencies:

    pip install -r requirements.txt
    pip install -e . --no-deps

Create local configuration:

    cp -n .env.example .env

Configure authorized provider credentials locally.

For AWS Bedrock, configure an authorized AWS profile.
For Azure AI, configure the endpoint, deployment and API key.

Never commit credentials.

## Demonstration

### General Business Assistance

    desk ask "What is a purchase order?"

### Model Selection

    desk ask "Explain invoice reconciliation" --provider azure

### Model Override

    desk ask "Explain procurement" --provider bedrock --model global.anthropic.claude-sonnet-5-5

### Temperature Configuration

    desk ask "Suggest customer service improvements" --temperature 1

Temperature compatibility depends on the model deployment.

### Zero-Cost Resilience Demonstration

    desk ask "Test resilience" --simulate 429

    desk ask "Test timeout" --simulate timeout

### Automated Tests

    python -m unittest discover -s tests -p "test_ch01.py" -v

## Engineering Golden Rules

1. Business value first.
2. Customer-centric product design.
3. Data quality by design.
4. AI FinOps and cost optimization.
5. Evidence-backed and trustworthy AI.
6. Security and responsible AI.
7. Reliability and resilience.
8. Observability and measurable outcomes.
9. Actual evidence instead of fabricated results.
10. Incremental product evolution.

## Engineering Highlights

- Dual-provider abstraction.
- One model invocation per normal request.
- Maximum three attempts for retryable failures.
- Exponential backoff with jitter.
- No retries for permanent validation errors.
- Configurable output token budget.
- Response completeness detection.
- Metadata-only usage logging.
- Configurable monetary cost calculation.
- Automated testing without live API consumption.

## Challenge 1 Results

- Automated tests: 14/14 passed.
- Official Break-it experiments: 3/3 executed.
- Live provider requests: 10.
- Complete responses: 7.
- Incomplete responses: 1.
- Validation failures: 2.
- Reported token consumption: 2,641.
- Simulated resilience tests consumed zero API tokens.

Failed request token usage is unknown.

## Security

- Credentials are excluded from Git.
- AWS credentials are maintained outside the repository.
- Application metrics exclude raw prompts and responses.
- Synthetic data is used for business experiments.
- Raw provider error bodies are not exposed by the CLI.

These controls are a baseline, not a complete
production security certification.

## Known Limitations

- Actual deployment pricing is unavailable.
- Monetary cost estimation remains partially satisfied.
- No conversational memory or streaming yet.
- No internal policy retrieval or live order access.
- Temperature 0 was rejected by the tested deployment.
- The full optional temperature experiment was not completed.
- Business ROI has not yet been measured.

## Documentation

- [Product Vision](PRODUCT.md)
- [Engineering Scorecard](SCORECARD.md)
- [Experiment Notes](NOTES.md)
- [Challenge 1 Requirements](docs/challenges/CH01.md)
- [Model Comparison](reports/CH01_MODEL_COMPARISON.md)
- [Temperature Experiment](reports/CH01_TEMPERATURE_EXPERIMENT.md)

## Development Approach

The product is developed incrementally through hackathon
challenges using AI-assisted implementation, human execution,
automated testing and evidence-based validation.

## Release History

| Tag | Milestone |
|---|---|
| seed-v1 | Synthetic data foundation |
| ch01 | Single-call LLM assistant |

---

## Challenge 2 - Conversation and Context Engineering

Status: Functionally validated

### Capabilities delivered

- Interactive multi-turn conversations.
- Live response streaming across two LLM providers.
- Conversation persistence using local JSON sessions.
- Cross-provider conversation portability.
- Reset, history and usage commands.
- Estimated context budget and sliding-window management.
- Optional first-turn context pinning.
- Per-turn and cumulative token accounting.
- Time to first visible text chunk (TTFT).
- Configurable request limits.
- Automated engineering KPI reports and charts.

### Quick start

    desk chat --provider azure

    desk chat --provider bedrock

    desk chat --provider azure --pin-first

### Session commands

| Command | Purpose |
|---|---|
| /save NAME | Save conversation locally |
| /load NAME | Reload a saved conversation |
| /reset | Clear active conversation |
| /history | Show retained conversation turns |
| /stats | Show cumulative usage |
| /exit | Exit chat |

### Engineering results

| KPI | Result |
|---|---:|
| Live requests | 56 |
| Complete responses | 55 |
| Incomplete responses | 1 |
| Failed requests | 0 |
| Completion rate | 98.21% |
| Total tokens | 27,692 |
| Average latency | 2.373 seconds |
| Average TTFT | 1.855 seconds |
| Usage capture | 100% |
| Automated tests | 32/32 |
| Official acceptance criteria | 3/3 |
| Break-it experiments | 2/2 |
| Context pinning stretch | Passed |

### Visual engineering evidence

![Context growth](reports/charts/ch02_context_growth.png)

![Context eviction](reports/charts/ch02_context_eviction.png)

![Provider performance](reports/charts/ch02_model_performance.png)

### Detailed evidence

- [Challenge 2 documentation](docs/challenges/CH02.md)
- [Engineering KPI report](reports/CH02_KPI_REPORT.md)
- [Machine-readable KPIs](reports/CH02_KPI_SUMMARY.json)
- [Experiment evidence](reports/experiments/ch02/)
- [Engineering scorecard](SCORECARD.md)

### Reproduce deterministic reports

    python -m scripts.generate_kpi_report --challenge ch02

    python -m unittest discover -s tests -v

Report generation and automated mocked tests require
no additional LLM requests.

### Current limitations

- Context token estimation is approximate.
- Older information can be excluded from model context.
- Session files are local JSON, not encrypted.
- No production authentication or tenant isolation.
- Monetary API pricing remains unavailable.
- Unstructured responses are not guaranteed to be JSON.
- Provider comparisons use unequal workloads.

Challenge 3 introduces structured outputs and validation.

---

## Challenge 3 - Structured Outputs

**Status: Functionally validated**

Desk now converts unstructured customer emails into
validated, machine-readable business records.

### Capabilities

- Native JSON-schema structured outputs.
- Pydantic business data contracts.
- Multi-intent customer request extraction.
- Controlled validation repair and escalation.
- Deterministic accuracy evaluation.
- Prompt versioning and regression testing.
- SKU hallucination monitoring.
- AI quality, reliability and FinOps dashboards.

### Measured outcomes

| KPI | Result |
|---|---:|
| Customer emails processed | 30/30 |
| First-pass schema validity | 100% |
| Baseline field accuracy | 98.33% |
| Baseline exact record accuracy | 86.67% |
| Multi-intent accuracy | 100% |
| Targeted prompt improvement | 50% to 100% |
| Specific-product return tests | 2/2 |
| Unsupported SKUs | 0 |
| Cumulative automated tests | 61/61 |

### AI quality dashboard

![Field Accuracy](reports/charts/ch03_field_accuracy.png)

![Prompt Improvement](reports/charts/ch03_prompt_improvement.png)

![Engineering Maturity](reports/charts/ch03_engineering_maturity.png)

### Provider and token optimization

Challenge 3 uses Azure OpenAI exclusively for live
inference. AWS Bedrock was not invoked to avoid
duplicate workloads and unnecessary token consumption.

Dual-provider support is retained for future use.

### Documentation and evidence

- [Challenge 3 documentation](docs/challenges/CH03.md)
- [Engineering KPI report](reports/CH03_KPI_REPORT.md)
- [Machine-readable KPIs](reports/CH03_KPI_SUMMARY.json)

### Reproduce evaluation and reporting

    python -m desk.evaluation
    python -m scripts.generate_ch03_kpis
    python -m scripts.generate_ch03_report
    python -m unittest discover -s tests -v

These evaluation and reporting commands do not
require additional LLM inference.

<!-- CH04-RELEASE-SECTION -->
## CH04 - Evidence-grounded policy assistant

Desk supports local policy indexing, semantic retrieval,
cited answers and grounded conversations.

Commands:

- `desk ingest`
- `desk ask "What is the current return window?" --debug`
- `desk chat --rag --provider azure`
- `desk ask "General question" --general`

The original CH02 streaming conversation remains available
through `desk chat`.

See [CH04 documentation](docs/challenges/CH04.md)
and [KPI report](reports/CH04_KPI_REPORT.md).

<!-- CH05-PRODUCT-INCREMENT -->
## CH05 — Governed Knowledge Intelligence

DESK combines hybrid retrieval, conversational rewriting,
policy authority and adaptive reranking.

### Executive Scorecard

| Executive KPI | Result |
|---|---:|
| Retrieval configurations evaluated | 10 |
| Golden evaluation questions | 40 |
| Recall@5 | 100% |
| Recall improvement | +23.75 percentage points |
| MRR | 0.9875 |
| Selective reranking latency reduction | 34.78% |
| Original answer benchmark | 95% |
| Targeted evaluator regression | 8/8 |
| Automated regression tests | 96/96 |
| Recorded token usage visibility | 100% |

![CH05 architecture evolution](reports/charts/ch05_architecture_evolution.png)

### Competitive Differentiators

- Evidence-driven architecture selection.
- Adaptive retrieval instead of unnecessary reranking.
- Explicit business policy authority and supersession.
- Complementary evidence protection.
- Evaluation of the evaluator.
- AI FinOps and component-level resource accountability.
- Responsible abstention and progressive trust engineering.

### Explore the Product

- [Competitive differentiators](docs/DIFFERENTIATORS.md)
- [CH05 product case study](docs/challenges/CH05.md)
- [Machine-readable KPIs](reports/CH05_KPI_SUMMARY.json)

### Demonstration

    desk ask "What is the current return window for opened products?" --debug
    desk ask "What is the price of MS-VLV-0200?"
    desk chat --rag

### AI FinOps

![CH05 FinOps](reports/charts/ch05_finops_allocation.png)

CH05 recorded 110,813 tokens across 124 requests.
Approximately 60.22% of tokens were associated
with faithfulness evaluation.

The evaluator remains outside the default
customer-facing request path.

These results represent a controlled hackathon
benchmark, not production performance guarantees.

<!-- CH06-PRODUCT-INCREMENT -->
## CH06 — Controlled Tool Execution

Five validated business functions, native SDK orchestration and evidence-driven improvement.

| Measure | Observed |
|---|---|
| Full regression | 159 passing tests |
| CH06 regression | 63 passing tests |
| Live model requests | 40 |
| Known tokens | 27,803 |
| Complete usage records | 40 |
| Successful tool calls | 10/11 |
| Monetary cost | Unknown |
| baseline: selection / schema | 12/12 / 12/12 |
| bad_description: selection / schema | 12/12 / 12/12 |

![Selection](reports/charts/ch06_selection.png)

![FinOps](reports/charts/ch06_finops.png)

[Design and acceptance](docs/challenges/CH06.md) · [Decisions](docs/decisions/CH06.md) · [Learning](docs/learning/CH06.md)

CH07–CH10 are the next target; CH11–CH15 remain future roadmap. Release tag pending until Git verification.


<!-- CH07-PRODUCT-INCREMENT -->
## CH07 — Bounded autonomy
5 orders, 11 inventory lines and 5 local drafts verified; 27642 live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07](docs/challenges/CH07.md).
