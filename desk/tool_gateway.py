"""Validated execution and metadata-only tool auditing."""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from desk.tool_registry import REGISTRY
from desk.business_tools import BusinessToolError
from desk.safe_calculator import CalculationError


import os

# DESK_AUDIT_FILE lets tests and other deployments redirect the audit log; the default is unchanged.
AUDIT_FILE = Path(os.getenv("DESK_AUDIT_FILE", "reports/tool_metrics.jsonl"))
MAX_ARGUMENT_BYTES = 4096
MAX_RESULT_BYTES = 24000


def failure(code, message):
    return {
        "success": False,
        "data": None,
        "error": {
            "code": code,
            "message": message
        }
    }


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("Invalid JSON constant")


def execute_tool(name, arguments, request_id=None,
                 registry=None, challenge='ch06',
                 provider_call_id=None):
    """Validate, execute and audit an allowlisted tool."""

    registry = REGISTRY if registry is None else registry
    started = time.perf_counter()
    call_id = provider_call_id or str(uuid.uuid4())
    executed = False
    validation_pass = False
    known_tool = isinstance(name, str) and name in registry

    try:
        if not known_tool:
            result = failure(
                "UNKNOWN_TOOL",
                "Requested tool is not permitted."
            )

        elif not isinstance(arguments, str):
            result = failure(
                "INVALID_ARGUMENTS",
                "Arguments must be JSON text."
            )

        elif len(arguments.encode("utf-8")) > MAX_ARGUMENT_BYTES:
            result = failure(
                "ARGUMENT_LIMIT",
                "Arguments exceed the permitted size."
            )

        else:
            payload = json.loads(
                arguments,
                object_pairs_hook=unique_keys,
                parse_constant=reject_constant
            )

            contract, function, _ = registry[name]

            validated = contract.model_validate(payload)
            validation_pass = True

            executed = True
            data = function(**validated.model_dump())

            result = {
                "success": True,
                "data": data,
                "error": None
            }

            size = len(json.dumps(
                result, allow_nan=False
            ).encode("utf-8"))

            if size > MAX_RESULT_BYTES:
                result = failure(
                    "RESULT_LIMIT",
                    "Tool result exceeds permitted size."
                )

    except ValidationError:
        result = failure(
            "INVALID_ARGUMENTS",
            "Arguments do not match the tool contract."
        )

    except BusinessToolError as error:
        result = failure(error.code, str(error))

    except CalculationError:
        result = failure(
            "CALCULATION_ERROR",
            "Invalid or unsupported arithmetic."
        )

    except (ValueError, RecursionError):
        result = failure(
            "INVALID_DATA",
            "Invalid JSON or tool data."
        )

    except Exception:
        result = failure(
            "TOOL_EXECUTION_ERROR",
            "The business tool could not complete."
        )

    audit = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "challenge": challenge,
        "request_id": request_id,
        "tool_call_id": call_id,
        "tool": name if known_tool else "unknown",
        "validation_pass": validation_pass,
        "executed": executed,
        "success": result["success"],
        "error_code": (
            result["error"]["code"]
            if result["error"] else None
        ),
        "result_bytes": len(json.dumps(result).encode("utf-8")),
        "latency_seconds": round(
            time.perf_counter() - started, 6
        )
    }

    try:
        AUDIT_FILE.parent.mkdir(
            parents=True, exist_ok=True
        )
        with AUDIT_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(audit) + "\n")

    except OSError:
        return failure(
            "AUDIT_UNAVAILABLE",
            "Tool result withheld because audit logging failed."
        )

    return result
