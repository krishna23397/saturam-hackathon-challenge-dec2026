"""Raw SDK streaming for Bedrock and Azure."""

import os
import sys
import time
import uuid
import random

from desk.llm import build_client, is_retryable
from desk.metrics import calculate_cost


SYSTEM_PROMPT = (
    "You are Desk, the customer operations assistant "
    "for Meridian Supply Co., a B2B industrial supplier. "
    "Be professional, concise, helpful and customer-centric. "
    "Use the conversation history for follow-up questions. "
    "If you do not know something, say so. "
    "Do not invent company policies, prices or order details. "
    "Do not claim to have accessed company systems."
)


def provider_events(
    client, provider, model, messages, max_tokens
):
    """Normalize provider streaming events."""

    if provider == "bedrock":

        response = client.converse_stream(
            modelId=model,
            system=[{"text": SYSTEM_PROMPT}],
            messages=[
                {
                    "role": message["role"],
                    "content": [
                        {"text": message["content"]}
                    ],
                }
                for message in messages
            ],
            inferenceConfig={
                "maxTokens": max_tokens
            },
        )

        stream = response["stream"]

        try:
            for event in stream:

                if "contentBlockDelta" in event:
                    delta = event[
                        "contentBlockDelta"
                    ].get("delta", {})

                    if delta.get("text"):
                        yield "text", delta["text"]

                if "metadata" in event:
                    usage = event["metadata"].get(
                        "usage", {}
                    )

                    yield "usage", (
                        usage.get("inputTokens"),
                        usage.get("outputTokens"),
                    )

                if "messageStop" in event:
                    yield "stop", event[
                        "messageStop"
                    ].get("stopReason")

                if any(
                    key.endswith("Exception")
                    for key in event
                ):
                    raise RuntimeError(
                        "Provider stream error"
                    )

        finally:
            stream.close()

    elif provider == "azure":

        stream = client.responses.create(
            model=model,
            instructions=SYSTEM_PROMPT,
            input=messages,
            max_output_tokens=max_tokens,
            stream=True,
        )

        try:
            for event in stream:

                if event.type == "response.output_text.delta":
                    if event.delta:
                        yield "text", event.delta

                elif event.type in (
                    "response.completed",
                    "response.incomplete",
                    "response.failed",
                ):
                    response = event.response
                    usage = getattr(
                        response, "usage", None
                    )

                    if usage:
                        yield "usage", (
                            usage.input_tokens,
                            usage.output_tokens,
                        )

                    yield "stop", response.status

                elif event.type == "error":
                    raise RuntimeError(
                        "Provider stream error"
                    )

        finally:
            stream.close()

    else:
        raise ValueError("Unsupported provider")


def stream_reply(
    provider,
    model,
    messages,
    max_tokens=256,
    on_text=None,
):
    """Stream one conversation turn and collect metrics."""

    started = time.perf_counter()

    chunks = []
    first_token = None
    input_tokens = None
    output_tokens = None
    stop_reason = None
    error_type = None
    status = "failed"
    attempts = 0

    timeout = int(
        os.getenv("DESK_TIMEOUT_SECONDS", "30")
    )

    for attempt in range(1, 4):

        attempts = attempt
        error_type = None
        stop_reason = None
        input_tokens = None
        output_tokens = None

        try:
            client = build_client(provider, timeout)

            for kind, value in provider_events(
                client,
                provider,
                model,
                messages,
                max_tokens,
            ):

                if kind == "text":

                    if first_token is None:
                        first_token = (
                            time.perf_counter() - started
                        )

                    chunks.append(value)

                    if on_text:
                        on_text(value)

                elif kind == "usage":
                    input_tokens, output_tokens = value

                elif kind == "stop":
                    stop_reason = value

            if stop_reason in (
                "end_turn",
                "stop_sequence",
                "completed",
            ) and chunks:
                status = "success"

            elif stop_reason in (
                "max_tokens",
                "incomplete",
            ):
                status = "incomplete"

            else:
                status = "failed"
                error_type = "UnexpectedStreamTermination"

            break

        except KeyboardInterrupt:
            status = "failed"
            error_type = "Interrupted"
            break

        except Exception as error:

            error_type = type(error).__name__

            # Never retry after displaying partial text.
            if (
                chunks
                or input_tokens is not None
                or output_tokens is not None
                or attempt == 3
                or not is_retryable(error)
            ):
                break

            delay = 2 ** (attempt - 1)
            delay += random.uniform(0, 0.25)

            print(
                f"\nRetrying after {error_type} "
                f"in {delay:.2f}s...",
                file=sys.stderr,
            )

            time.sleep(delay)

    total = (
        input_tokens + output_tokens
        if input_tokens is not None
        and output_tokens is not None
        else None
    )

    configured_model = os.getenv(
        "BEDROCK_MODEL_ID"
        if provider == "bedrock"
        else "AZURE_OPENAI_MODEL"
    )

    cost = (
        calculate_cost(
            provider, input_tokens, output_tokens
        )
        if model == configured_model
        else None
    )

    metrics = {
        "request_id": str(uuid.uuid4()),
        "challenge": "ch02",
        "provider": provider,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total,
        "latency_seconds": round(
            time.perf_counter() - started, 3
        ),
        "ttft_seconds": (
            round(first_token, 3)
            if first_token is not None
            else None
        ),
        "estimated_cost_usd": cost,
        "attempts": attempts,
        "status": status,
        "error_type": error_type,
        "stop_reason": stop_reason,
        "simulated": False,
        "usage_complete": (
            total is not None
            and attempts == 1
            and status in ("success", "incomplete")
        ),
    }

    return "".join(chunks), metrics
