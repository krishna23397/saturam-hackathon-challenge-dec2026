"""CH03: Batch processing of customer emails."""

import json
import time
from pathlib import Path

from desk.extraction import extract_email


def run_batch():

    source_dir = Path("data/emails")
    output_dir = Path("reports/ch03")

    output_dir.mkdir(parents=True, exist_ok=True)

    emails = sorted(source_dir.glob("*.txt"))

    if len(emails) != 30:
        raise ValueError(
            f"Expected 30 emails, found {len(emails)}"
        )

    results_path = output_dir / "results.jsonl"
    review_path = output_dir / "needs_review.jsonl"
    summary_path = output_dir / "batch_summary.json"

    if any(p.exists() for p in [
        results_path, review_path, summary_path
    ]):
        raise FileExistsError(
            "Previous batch evidence exists. "
            "Archive it before starting another batch."
        )

    started = time.perf_counter()

    results = []

    print("=" * 60)
    print("DESK | CH03 STRUCTURED EXTRACTION")
    print("Provider: Azure")
    print("Total emails:", len(emails))
    print("=" * 60)

    with results_path.open("x") as valid_file, \
         review_path.open("x") as review_file:

        for index, source in enumerate(emails, 1):

            result = extract_email(
                email_text=source.read_text(
                    encoding="utf-8"
                ),
                email_id=source.stem,
            )

            results.append(result)

            target = (
                valid_file
                if result["status"] == "valid"
                else review_file
            )

            target.write(json.dumps(result) + "\n")
            target.flush()

            print(
                f"[{index:02d}/{len(emails)}] "
                f"{source.stem} | "
                f"{result['status']} | "
                f"Tokens: {result['total_tokens']} | "
                f"Latency: {result['latency_seconds']}s | "
                f"Repairs: {result['repair_attempts']}",
                flush=True,
            )

            # Stop on permanent provider/configuration failures.
            fatal_errors = {
                "AuthenticationError",
                "PermissionDeniedError",
                "BadRequestError",
                "NotFoundError",
                "KeyError",
            }

            if any(
                error.get("type") in fatal_errors
                for error in result["errors"]
            ):
                print("Batch stopped: provider/configuration error")
                break

    valid = [
        r for r in results
        if r["status"] == "valid"
    ]

    review = [
        r for r in results
        if r["status"] != "valid"
    ]

    first_pass = sum(
        r["first_pass_valid"] for r in results
    )

    repaired = sum(
        r["status"] == "valid"
        and r["repair_attempts"] > 0
        for r in results
    )

    count = len(results)

    summary = {
        "challenge": "ch03",
        "provider": "azure",
        "emails_expected": len(emails),
        "emails_processed": count,
        "emails_unprocessed": len(emails) - count,
        "batch_complete": count == len(emails),
        "valid_outputs": len(valid),
        "needs_review": len(review),
        "first_pass_valid": first_pass,
        "repaired_successfully": repaired,
        "valid_rate_pct": round(
            100 * len(valid) / count, 2
        ),
        "first_pass_rate_pct": round(
            100 * first_pass / count, 2
        ),
        "review_rate_pct": round(
            100 * len(review) / count, 2
        ),
        "api_attempts": sum(
            r["api_attempts"] for r in results
        ),
        "repair_attempts": sum(
            r["repair_attempts"] for r in results
        ),
        "known_input_tokens": sum(
            r["input_tokens"] for r in results
        ),
        "known_output_tokens": sum(
            r["output_tokens"] for r in results
        ),
        "known_total_tokens": sum(
            r["total_tokens"] for r in results
        ),
        "usage_complete_pct": round(
            100 * sum(
                r["usage_complete"] for r in results
            ) / count, 2
        ),
        "average_latency_seconds": round(
            sum(
                r["latency_seconds"] for r in results
            ) / count, 3
        ),
        "estimated_cost_usd": (
            sum(
                r["estimated_cost_usd"]
                for r in results
            )
            if all(
                r["estimated_cost_usd"] is not None
                for r in results
            )
            else None
        ),
        "batch_duration_seconds": round(
            time.perf_counter() - started, 3
        ),
    }

    summary_path.write_text(
        json.dumps(summary, indent=2) + "\n"
    )

    print("\n===== BATCH SUMMARY =====")
    print(json.dumps(summary, indent=2))

    return 0 if summary["batch_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(run_batch())
