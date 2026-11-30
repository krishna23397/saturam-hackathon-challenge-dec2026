"""Desk command-line interface."""

import argparse
import sys

from desk.llm import ask
from desk.metrics import record_metrics, print_footer


def main():
    parser = argparse.ArgumentParser(
        prog="desk",
        description=(
            "Desk - Trusted Agentic AI "
            "for Enterprise Customer Operations"
        ),
    )

    commands = parser.add_subparsers(
        dest="command", required=True
    )

    ask_parser = commands.add_parser(
        "ask", help="Ask a general business question"
    )

    ask_parser.add_argument("question")

    ask_parser.add_argument(
        "--provider",
        choices=["bedrock", "azure"],
        default=None,
    )

    ask_parser.add_argument(
        "--model",
        default=None,
    )

    ask_parser.add_argument(
        "--temperature",
        type=float,
        default=None,
    )

    ask_parser.add_argument(
        "--simulate",
        choices=["429", "timeout"],
        default=None,
        help="Simulate failure without making API calls",
    )


    chat_parser = commands.add_parser("chat", help="Start a conversation")

    chat_parser.add_argument(
        "--provider", choices=["bedrock", "azure"]
    )
    chat_parser.add_argument("--model")
    chat_parser.add_argument("--context-budget", type=int)
    chat_parser.add_argument("--pin-first", action="store_true")
    chat_parser.add_argument("--max-turns", type=int)

    args = parser.parse_args()


    if args.command == "chat":
        from desk.chat import chat

        return chat(
            provider=args.provider,
            model=args.model,
            context_budget=args.context_budget,
            pin_first=args.pin_first,
            max_turns=args.max_turns,
        )

    if args.command == "ask":
        answer, metrics = ask(
            question=args.question,
            provider=args.provider,
            model=args.model,
            temperature=args.temperature,
            simulate=args.simulate,
        )

        print("\nDesk | Meridian Supply Co.")
        print("=" * 40)

        if answer:
            print(answer)

        if metrics["status"] == "failed":
            print(
                "\nRequest failed after "
                f"{metrics['attempts']} attempt(s). "
                f"Reason: {metrics['error_type']}.",
                file=sys.stderr,
            )

        elif metrics["status"] == "incomplete":
            print(
                "\nWarning: Response is incomplete.",
                file=sys.stderr,
            )

        print_footer(metrics)

        try:
            record_metrics(metrics)

        except OSError:
            print(
                "Warning: Unable to persist metrics.",
                file=sys.stderr,
            )
            return 1

        return (
            0 if metrics["status"] == "success"
            else 1
        )


if __name__ == "__main__":
    sys.exit(main())
