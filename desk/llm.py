"""Challenge 1: raw SDK integration and controlled retries."""

import os
import time
import random
import uuid

import boto3
import openai

from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    ReadTimeoutError,
    EndpointConnectionError,
)

from dotenv import load_dotenv

from desk.metrics import calculate_cost


SYSTEM_PROMPT = (
    "You are Desk, the customer operations assistant "
    "for Meridian Supply Co., a B2B industrial supplier. "
    "Provide concise, professional and relevant assistance "
    "for general business and product questions. "
    "Do not claim to have accessed company systems."
)

MAX_ATTEMPTS = 3


class SimulatedRateLimit(Exception):
    pass


class SimulatedTimeout(Exception):
    pass


def is_retryable(error):
    """Retry transient errors, not permanent failures."""

    if isinstance(error, (
        SimulatedRateLimit,
        SimulatedTimeout,
        ConnectTimeoutError,
        ReadTimeoutError,
        EndpointConnectionError,
        openai.APITimeoutError,
        openai.APIConnectionError,
        openai.RateLimitError,
    )):
        return True

    if isinstance(error, ClientError):
        code = error.response.get(
            "Error", {}
        ).get("Code", "")

        status = error.response.get(
            "ResponseMetadata", {}
        ).get("HTTPStatusCode")

        return (
            status in {429, 500, 502, 503, 504}
            or code in {
                "ThrottlingException",
                "TooManyRequestsException",
                "ServiceUnavailableException",
                "ModelTimeoutException",
                "InternalServerException",
            }
        )

    return getattr(
        error, "status_code", None
    ) in {429, 500, 502, 503, 504}


def retry_delay(error, attempt, cap=60.0):
    """Seconds to wait: the provider's Retry-After header if present, else exponential backoff."""

    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None) or {}
    for name in ("retry-after-ms", "retry-after"):
        value = headers.get(name) if hasattr(headers, "get") else None
        try:
            if value is not None:
                seconds = float(value) / (1000 if name.endswith("ms") else 1)
                return min(cap, max(0.0, seconds)) + random.uniform(0, 0.25)
        except (TypeError, ValueError):
            pass
    return min(cap, 2 ** (attempt - 1)) + random.uniform(0, 0.25)


def create_with_retry(client, remaining_seconds, attempts=5, sleep=time.sleep, **kwargs):
    """CH09: Responses-API call for agent loops with CH01 retry rules.

    Found by the CH09 60-step run: the agent loops made one attempt, so one HTTP 429 (tokens-per-minute quota)
    ended a whole task. Only retryable errors are retried, never past the agent's remaining time budget.
    Returns (response, attempts_used); re-raises the last error otherwise.
    """

    for attempt in range(1, attempts + 1):
        try:
            return client.responses.create(**kwargs), attempt
        except Exception as error:
            if not is_retryable(error) or attempt == attempts:
                raise
            delay = retry_delay(error, attempt)
            if delay >= remaining_seconds():
                raise
            sleep(delay)


def retry_delay(error, attempt, cap=60.0):
    """Seconds to wait: the provider's Retry-After header if present, else exponential backoff."""

    response = getattr(error, "response", None)
    headers = getattr(response, "headers", None) or {}
    for name in ("retry-after-ms", "retry-after"):
        value = headers.get(name) if hasattr(headers, "get") else None
        try:
            if value is not None:
                seconds = float(value) / (1000 if name.endswith("ms") else 1)
                return min(cap, max(0.0, seconds)) + random.uniform(0, 0.25)
        except (TypeError, ValueError):
            pass
    return min(cap, 2 ** (attempt - 1)) + random.uniform(0, 0.25)


def create_with_retry(client, remaining_seconds, attempts=5, sleep=time.sleep, **kwargs):
    """CH09: Responses-API call for agent loops with CH01 retry rules.

    Found by the CH09 60-step run: the agent loops made one attempt, so one HTTP 429 (tokens-per-minute quota)
    ended a whole task. Only retryable errors are retried, never past the agent's remaining time budget.
    Returns (response, attempts_used); re-raises the last error otherwise.
    """

    for attempt in range(1, attempts + 1):
        try:
            return client.responses.create(**kwargs), attempt
        except Exception as error:
            if not is_retryable(error) or attempt == attempts:
                raise
            delay = retry_delay(error, attempt)
            if delay >= remaining_seconds():
                raise
            sleep(delay)


def build_client(provider, timeout):
    """Create a provider client with SDK retries disabled."""

    if provider == "bedrock":
        session = boto3.Session(
            profile_name=os.getenv("AWS_PROFILE") or None,
            region_name=os.getenv(
                "AWS_DEFAULT_REGION", "us-east-1"
            ),
        )

        return session.client(
            "bedrock-runtime",
            config=Config(
                connect_timeout=min(10, timeout),
                read_timeout=timeout,
                retries={"total_max_attempts": 1},
            ),
        )

    if provider == "azure":
        return openai.OpenAI(
            api_key=os.environ["AZURE_OPENAI_API_KEY"],
            base_url=os.environ["AZURE_OPENAI_BASE_URL"],
            timeout=timeout,
            max_retries=0,
        )

    raise ValueError("Unsupported provider")


def invoke(
    client, provider, model, question,
    max_tokens, temperature=None,
    instructions=None
):
    """Execute one model request."""

    if provider == "bedrock":
        inference = {"maxTokens": max_tokens}

        if temperature is not None:
            inference["temperature"] = temperature

        response = client.converse(
            modelId=model,
            system=[{"text": instructions or SYSTEM_PROMPT}],
            messages=[
                {
                    "role": "user",
                    "content": [{"text": question}],
                }
            ],
            inferenceConfig=inference,
        )

        answer = "\n".join(
            block["text"]
            for block in response["output"]["message"]["content"]
            if "text" in block
        )

        usage = response.get("usage", {})

        return (
            answer,
            usage.get("inputTokens"),
            usage.get("outputTokens"),
            response.get("stopReason"),
        )

    params = {
        "model": model,
        "instructions": instructions or SYSTEM_PROMPT,
        "input": question,
        "max_output_tokens": max_tokens,
    }

    if temperature is not None:
        params["temperature"] = temperature

    response = client.responses.create(**params)

    usage = response.usage

    return (
        response.output_text,
        getattr(usage, "input_tokens", None),
        getattr(usage, "output_tokens", None),
        response.status,
    )


def ask(
    question,
    provider=None,
    model=None,
    temperature=None,
    simulate=None,
    instructions=None,
    challenge="ch01",
):
    """Return answer and operational metrics."""

    load_dotenv()

    start = time.perf_counter()

    provider = provider or os.getenv(
        "LLM_PROVIDER", "bedrock"
    )

    metrics = {
        "request_id": str(uuid.uuid4()),
        "challenge": challenge,
        "provider": provider,
        "model": None,
        "input_tokens": None,
        "output_tokens": None,
        "total_tokens": None,
        "estimated_cost_usd": None,
        "latency_seconds": None,
        "attempts": 0,
        "status": "failed",
        "error_type": None,
        "stop_reason": None,
        "simulated": bool(simulate),
        "usage_complete": False,
    }

    answer = None

    try:
        model_env = {
            "bedrock": "BEDROCK_MODEL_ID",
            "azure": "AZURE_OPENAI_MODEL",
        }

        if provider not in model_env:
            raise ValueError("Unsupported provider")

        configured_model = os.getenv(model_env[provider])

        model = model or configured_model

        if not model:
            raise ValueError("Model not configured")

        metrics["model"] = model

        max_chars = int(os.getenv(
            "DESK_MAX_INPUT_CHARS", "12000"
        ))

        max_tokens = int(os.getenv(
            "DESK_MAX_OUTPUT_TOKENS", "512"
        ))

        timeout = float(os.getenv(
            "DESK_TIMEOUT_SECONDS", "30"
        ))

        if max_chars <= 0 or max_tokens <= 0 or timeout <= 0:
            raise ValueError("Invalid configuration")

        if not question.strip():
            raise ValueError("Empty question")

        if len(question) > max_chars:
            raise ValueError("Question exceeds input limit")

        if temperature is not None:
            if not 0 <= temperature <= 1:
                raise ValueError("Temperature outside range")

        # Simulation bypasses all provider connections.
        client = (
            None if simulate
            else build_client(provider, timeout)
        )

        for attempt in range(1, MAX_ATTEMPTS + 1):

            metrics["attempts"] = attempt

            try:
                if simulate == "429":
                    raise SimulatedRateLimit()

                if simulate == "timeout":
                    raise SimulatedTimeout()

                answer, input_tokens, output_tokens, stop = invoke(
                    client,
                    provider,
                    model,
                    question,
                    max_tokens,
                    temperature,
                    **({"instructions": instructions}
                       if instructions is not None else {}),
                )

                metrics["input_tokens"] = input_tokens
                metrics["output_tokens"] = output_tokens
                metrics["stop_reason"] = stop

                if (
                    input_tokens is not None
                    and output_tokens is not None
                ):
                    metrics["total_tokens"] = (
                        input_tokens + output_tokens
                    )

                    # Rates apply only to the configured model.
                    if model == configured_model:
                        metrics["estimated_cost_usd"] = (
                            calculate_cost(
                                provider,
                                input_tokens,
                                output_tokens,
                            )
                        )

                    metrics["usage_complete"] = attempt == 1

                if not answer or not answer.strip():
                    metrics["error_type"] = "EmptyResponse"

                elif stop in {"max_tokens", "incomplete"}:
                    metrics["status"] = "incomplete"

                else:
                    metrics["status"] = "success"
                    metrics["error_type"] = None

                break

            except Exception as error:
                metrics["error_type"] = type(error).__name__

                if (
                    not is_retryable(error)
                    or attempt == MAX_ATTEMPTS
                ):
                    break

                delay = (
                    2 ** (attempt - 1)
                    + random.uniform(0, 0.25)
                )

                # No raw provider error bodies or secrets.
                import sys

                print(
                    f"Attempt {attempt} failed: "
                    f"{type(error).__name__}. "
                    f"Retrying in {delay:.2f}s...",
                    file=sys.stderr,
                )

                time.sleep(delay)

    except Exception as error:
        metrics["error_type"] = type(error).__name__

    finally:
        metrics["latency_seconds"] = round(
            time.perf_counter() - start, 3
        )

    # Simulated requests have no provider consumption.
    if simulate:
        metrics["input_tokens"] = 0
        metrics["output_tokens"] = 0
        metrics["total_tokens"] = 0
        metrics["estimated_cost_usd"] = 0.0
        metrics["usage_complete"] = True

    return answer, metrics
