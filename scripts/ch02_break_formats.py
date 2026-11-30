"""CH02-BR01: Measure unstructured output consistency."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from desk.streaming import stream_reply
from desk.memory import select_context
from desk.streaming import SYSTEM_PROMPT
from desk.metrics import record_metrics


load_dotenv()

provider = "azure"
model = os.environ["AZURE_OPENAI_MODEL"]

output_dir = Path("reports/experiments/ch02")
output_dir.mkdir(parents=True, exist_ok=True)

files = sorted(
    p for p in Path("data/emails").rglob("*")
    if p.is_file() and p.suffix.lower() in (
        ".txt", ".md", ".eml"
    )
)[:5]

if len(files) != 5:
    raise SystemExit("Expected five synthetic email files")

emails = "\n\n".join(
    f"EMAIL {i}\n{path.read_text(encoding='utf-8')}"
    for i, path in enumerate(files, 1)
)

question = (
    "Extract the order lines from these five "
    "customer emails. Include customer, product "
    "and quantity wherever available.\n\n"
    + emails
)

context = select_context(
    SYSTEM_PROMPT,
    [],
    question,
    budget=4096,
)

results = []

for trial in range(1, 4):

    print(f"\n===== TRIAL {trial} =====")

    answer, metrics = stream_reply(
        provider,
        model,
        context["messages"],
        max_tokens=1024,
        on_text=lambda text: print(
            text, end="", flush=True
        ),
    )

    record_metrics(metrics)

    print()

    (output_dir / f"br01_trial_{trial}.txt").write_text(
        answer, encoding="utf-8"
    )

    try:
        parsed = json.loads(answer)
        parseable = True
        output_format = type(parsed).__name__

    except json.JSONDecodeError:
        parseable = False

        if "```" in answer:
            output_format = "Fenced content"
        elif "|" in answer:
            output_format = "Possible Markdown table"
        else:
            output_format = "Prose or list"

    result = {
        "trial": trial,
        "request_id": metrics["request_id"],
        "status": metrics["status"],
        "json_parseable": parseable,
        "detected_format": output_format,
        "total_tokens": metrics["total_tokens"],
        "latency_seconds": metrics["latency_seconds"],
    }

    results.append(result)

    print("\nRESULT:", json.dumps(result))

    if metrics["status"] == "failed":
        print("Stopping after provider failure")
        break

report = {
    "experiment": "CH02-BR01",
    "email_files": [str(p) for p in files],
    "provider": provider,
    "model": model,
    "trials": results,
}

(output_dir / "br01_results.json").write_text(
    json.dumps(report, indent=2) + "\n"
)

print("\n===== EXPERIMENT SUMMARY =====")
print(json.dumps(report, indent=2))
