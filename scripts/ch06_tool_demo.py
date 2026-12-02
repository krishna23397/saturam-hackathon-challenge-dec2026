import argparse
import json
from desk.tool_calling import ask_tools


def format_pretty(result):
    lines = [
        "=" * 60,
        "DESK - Customer Operations Assistant",
        "=" * 60,
        "",
        result.get("answer") or "No answer returned.",
        "",
        "-" * 60,
        "EXECUTION INTELLIGENCE",
        "-" * 60,
        f"Status: {result.get('status')}",
        f"Request ID: {result.get('request_id')}",
        f"Tokens: {result.get('known_tokens')}",
        f"Usage complete: {result.get('usage_complete')}",
        f"Elapsed: {result.get('elapsed_seconds')} seconds",
        "",
        "TOOLS:"
    ]

    for call in result.get("calls", []):
        state = "SUCCESS" if call["success"] else "ERROR"
        lines.append(f"  {call['name']}: {state}")

        if call.get("error"):
            lines.append(
                f"    {call['error'].get('code')}"
            )

    if not result.get("calls"):
        lines.append("  No tools executed")

    lines.append("=" * 60)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Display a human-readable response"
    )
    args = parser.parse_args()

    result = ask_tools(args.question)

    if args.pretty:
        print(format_pretty(result))
    else:
        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
            default=str
        ))


if __name__ == "__main__":
    main()
