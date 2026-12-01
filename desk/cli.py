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
        "--legacy-rag",
        action="store_true",
        help="Use CH04 baseline retrieval"
    )

    ask_parser.add_argument(
        "--general",
        action="store_true",
        help="Use original non-RAG answering"
    )

    ask_parser.add_argument(
        "--debug",
        action="store_true",
        help="Display retrieved evidence and scores"
    )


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

    chat_parser.add_argument(
        "--rag",
        action="store_true",
        help="Enable evidence-grounded conversation"
    )

    ingest_parser = commands.add_parser(
        "ingest",
        help="Index Meridian policy documents"
    )

    ingest_parser.add_argument(
        "--directory",
        default="data/policies"
    )

    chat_parser.add_argument(
        "--legacy-rag",
        action="store_true",
        help="Use CH04 grounded conversation"
    )

    args = parser.parse_args()

    if args.command == "ask":
        if args.legacy_rag and (args.general or args.simulate):
            parser.error(
                "--legacy-rag cannot be combined "
                "with --general or --simulate"
            )

    if args.command == "chat" and args.legacy_rag:
        args.rag = True


    if args.command == "ingest":
        import json
        from desk.vector_store import ingest

        try:
            summary = ingest(args.directory)
            print(json.dumps(summary, indent=2))
            return 0

        except Exception as error:
            print(
                f"Ingestion failed: {error}",
                file=sys.stderr
            )
            return 1

    if args.command == "chat":

        if args.rag:
            if args.provider not in (None, "azure"):
                parser.error(
                    "Grounded chat supports Azure only"
                )

            if args.model is not None:
                parser.error(
                    "Grounded chat uses the configured "
                    "Azure model"
                )

        from desk.chat import chat

        return chat(
            provider="azure" if args.rag else args.provider,
            model=args.model,
            context_budget=args.context_budget,
            pin_first=args.pin_first,
            max_turns=args.max_turns,
            rag=args.rag,
            legacy_rag=args.legacy_rag,
        )

    if args.command == "ask":

        if not args.general and not args.simulate:

            if args.provider not in (None, "azure"):
                parser.error(
                    "Grounded RAG supports Azure only"
                )

            if args.model is not None or args.temperature is not None:
                parser.error(
                    "Model and temperature overrides "
                    "require --general"
                )

            try:
                trace = None

                if args.legacy_rag:
                    from desk.rag import ask_grounded

                    answer, metrics, retrieved = ask_grounded(
                        args.question,
                        debug=args.debug
                    )
                else:
                    from desk.advanced_rag import ask_advanced

                    answer, metrics, retrieved, trace = ask_advanced(
                        args.question,
                        debug=args.debug
                    )

                if args.debug:
                    print("\n--- RETRIEVED EVIDENCE ---")

                    for rank, chunk in enumerate(
                        retrieved, 1
                    ):
                        print(
                            f"Rank {rank}: "
                            f"[{chunk['citation']}]"
                        )
                        print(
                            "Similarity:",
                            chunk["similarity"]
                        )
                        print(chunk["text"])

                        if trace is not None:
                            print("RRF score:", chunk.get("rrf_score"))
                            print("Rerank score:", chunk.get("rerank_score"))

                    if trace is not None:
                        import json

                        print("\\n--- RETRIEVAL DECISIONS ---")
                        print(json.dumps({
                            "configuration": trace["configuration"],
                            "as_of": trace["as_of"],
                            "reranking_applied": trace["reranking_applied"],
                            "authority_decisions": trace["authority_decisions"],
                            "coverage_decisions": trace["coverage_decisions"],
                            "rewritten_question": trace["rewritten_question"]
                        }, indent=2))

                print("\nDesk | Meridian Supply Co.")
                print("=" * 40)
                print(answer)

                print_footer(metrics)
                record_metrics(metrics)

                return (
                    0 if metrics["answer_status"] in
                    {"answered", "abstained"}
                    else 1
                )

            except Exception as error:
                print(
                    f"RAG request failed: "
                    f"{type(error).__name__}",
                    file=sys.stderr
                )
                return 1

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
