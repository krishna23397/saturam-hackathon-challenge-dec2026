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
