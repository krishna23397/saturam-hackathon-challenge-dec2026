import os
import time
import json
from datetime import datetime, timezone
from pathlib import Path

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

try:
    model = os.environ["AZURE_OPENAI_MODEL"]

    client = OpenAI(
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        base_url=os.environ["AZURE_OPENAI_BASE_URL"],
        timeout=60,
        max_retries=0
    )

    print("Connecting to Azure AI...")
    print("Model:", model)

    start = time.perf_counter()

    response = client.responses.create(
        model=model,
        input="What is an AI agent? Explain in two sentences.",
        max_output_tokens=256
    )

    latency = time.perf_counter() - start
    usage = response.usage
    answer = response.output_text

    metrics = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": "azure",
        "model": model,
        "input_tokens": getattr(usage, "input_tokens", None),
        "output_tokens": getattr(usage, "output_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
        "latency_seconds": round(latency, 3),
        "stop_reason": response.status,
        "estimated_cost_usd": None,
        "status": (
            "success"
            if answer.strip() and response.status == "completed"
            else "incomplete_response"
        )
    }

    print("\n--- MODEL RESPONSE ---")
    print(answer)

    print("\n--- ENGINEERING METRICS ---")
    print(json.dumps(metrics, indent=2))

    Path("reports").mkdir(exist_ok=True)

    with open("reports/llm_metrics.jsonl", "a") as file:
        file.write(json.dumps(metrics) + "\n")

    print("\nMetrics saved to reports/llm_metrics.jsonl")

    if metrics["status"] != "success":
        raise SystemExit("Response incomplete or empty.")

    print("\nCONNECTION SUCCESSFUL")

except Exception as exc:
    print("\nCONNECTION FAILED")
    print("Error type:", type(exc).__name__)
    print("HTTP status:", getattr(exc, "status_code", None))
    print("Error code:", getattr(exc, "code", None))
    print("Error parameter:", getattr(exc, "param", None))
    print("Error message:", getattr(exc, "message", str(exc)))
    raise SystemExit(1)
