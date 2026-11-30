import os
import time
import json
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.config import Config
from dotenv import load_dotenv

load_dotenv()

profile = os.getenv("AWS_PROFILE", "hackathon")
region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
model_id = os.environ["BEDROCK_MODEL_ID"]

try:
    session = boto3.Session(
        profile_name=profile,
        region_name=region
    )

    client = session.client(
        "bedrock-runtime",
        config=Config(
            connect_timeout=10,
            read_timeout=60,
            retries={"total_max_attempts": 1}
        )
    )

    print("Connecting to AWS Bedrock...")
    print("Model:", model_id)

    start = time.perf_counter()

    response = client.converse(
        modelId=model_id,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "text": "What is an AI agent? Explain in two sentences."
                    }
                ]
            }
        ],
        inferenceConfig={
            "maxTokens": 256
        }
    )

    latency = time.perf_counter() - start

    answer = "\n".join(
        block["text"]
        for block in response["output"]["message"]["content"]
        if "text" in block
    )

    usage = response.get("usage", {})

    metrics = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": "bedrock",
        "model": model_id,
        "input_tokens": usage.get("inputTokens"),
        "output_tokens": usage.get("outputTokens"),
        "total_tokens": usage.get("totalTokens"),
        "latency_seconds": round(latency, 3),
        "stop_reason": response.get("stopReason"),
        "estimated_cost_usd": None,
        "status": "success" if answer.strip() else "empty_response"
    }

    print("\n--- MODEL RESPONSE ---")
    print(answer)

    print("\n--- ENGINEERING METRICS ---")
    print(json.dumps(metrics, indent=2))

    Path("reports").mkdir(exist_ok=True)

    with open("reports/llm_metrics.jsonl", "a") as file:
        file.write(json.dumps(metrics) + "\n")

    print("\nMetrics saved to reports/llm_metrics.jsonl")

    if not answer.strip():
        raise SystemExit("Model returned no text.")

    print("\nCONNECTION SUCCESSFUL")

except Exception as exc:
    print("\nCONNECTION FAILED")
    print("Error type:", type(exc).__name__)
    print("Error:", exc)
    raise SystemExit(1)
