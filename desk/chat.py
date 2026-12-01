"""Interactive conversation controller."""

import os
import uuid

from dotenv import load_dotenv

from desk.memory import select_context
from desk.sessions import save_session, load_session
from desk.streaming import SYSTEM_PROMPT, stream_reply
from desk.metrics import record_metrics, print_footer


def chat(
    provider=None,
    model=None,
    context_budget=None,
    pin_first=False,
    max_turns=None,
    rag=False,
    legacy_rag=False,
):

    load_dotenv()

    provider = provider or os.getenv(
        "LLM_PROVIDER", "bedrock"
    )

    if rag and provider != "azure":
        print("Grounded chat requires Azure.")
        return 1

    if provider not in ("bedrock", "azure"):
        print("Unsupported provider.")
        return 1

    model = model or os.getenv(
        "BEDROCK_MODEL_ID"
        if provider == "bedrock"
        else "AZURE_OPENAI_MODEL"
    )

    if not model:
        print("Model configuration is missing.")
        return 1

    budget = (
        context_budget
        if context_budget is not None
        else int(os.getenv(
            "DESK_CONTEXT_BUDGET", "4096"
        ))
    )

    max_output = int(os.getenv(
        "DESK_CHAT_MAX_OUTPUT_TOKENS", "256"
    ))

    max_turns = (
        max_turns
        if max_turns is not None
        else int(os.getenv(
            "DESK_CHAT_MAX_TURNS", "60"
        ))
    )

    pin_first = pin_first or (
        os.getenv(
            "DESK_PIN_FIRST", "false"
        ).lower() == "true"
    )

    if min(budget, max_output, max_turns) <= 0:
        print("Chat limits must be positive.")
        return 1

    history = []
    session_id = str(uuid.uuid4())

    running_input = 0
    running_output = 0
    unknown_usage_turns = 0
    turn = 0

    print("\nDesk | Meridian Supply Co.")
    print(
        "Challenge 4 - Grounded Conversation"
        if rag and legacy_rag
        else "Challenge 5 - Advanced Grounded Conversation"
        if rag else "Challenge 2 - Conversation"
    )
    print(f"Provider: {provider}")
    print(f"Model: {model}")
    print(f"Estimated context budget: {budget}")
    print(f"Pin first turn: {pin_first}")

    print(
        "\nCommands: /reset, /save NAME, "
        "/load NAME, /history, /stats, /exit"
    )

    print(
        "Use synthetic data only. Saved sessions "
        "contain conversation text in local JSON files."
    )

    while True:

        try:
            question = input("\nYou: ").strip()

        except (EOFError, KeyboardInterrupt):
            print("\nSession closed.")
            return 0

        if not question:
            continue

        if question == "/exit":
            print("Session closed.")
            return 0

        if question == "/reset":
            history = []
            print(
                "Conversation cleared. "
                "Usage totals retained."
            )
            continue

        if question == "/history":
            print(
                f"Stored conversation turns: "
                f"{len(history) // 2}"
            )
            continue

        if question == "/stats":
            print(f"API request turns: {turn}")
            print(f"Known input tokens: {running_input}")
            print(f"Known output tokens: {running_output}")
            print(
                "Known total tokens: "
                f"{running_input + running_output}"
            )
            print(
                "Turns with incomplete usage: "
                f"{unknown_usage_turns}"
            )
            continue

        if question.startswith("/"):

            command, _, name = question.partition(" ")

            try:
                if command == "/save":
                    path = save_session(
                        name.strip(), history
                    )
                    print(f"Session saved: {path}")

                elif command == "/load":
                    history = load_session(name.strip())
                    print(
                        f"Session loaded: "
                        f"{len(history) // 2} turns"
                    )
                    print(
                        "Usage totals cover this "
                        "running process only."
                    )

                else:
                    print("Unknown command.")

            except (ValueError, OSError):
                print(
                    "Session operation failed. "
                    "Check the session name and file."
                )

            continue

        if turn >= max_turns:
            print(
                "Request limit reached. "
                "Save your session and use /exit."
            )
            continue

        try:
            context = select_context(
                SYSTEM_PROMPT,
                history,
                question,
                budget=budget,
                pin_first=pin_first,
            )

        except ValueError as error:
            print(f"Context rejected: {error}")
            continue

        turn += 1

        print(
            f"\n[Turn {turn} | "
            f"Estimated input: "
            f"{context['estimated_input_tokens']} | "
            f"Excluded turns: "
            f"{context['dropped_turns']}]"
        )

        print("Desk: ", end="", flush=True)

        rewrite_metrics = {}

        if rag:
            try:
                selected_history = [
                    message
                    for message in context["messages"][:-1]
                    if message["role"] in (
                        "user", "assistant"
                    )
                ]

                if legacy_rag:
                    from desk.rag import ask_grounded

                    answer, metrics, retrieved = ask_grounded(
                        question,
                        history=selected_history
                    )
                else:
                    from desk.advanced_rag import ask_advanced

                    answer, metrics, retrieved, trace = ask_advanced(
                        question,
                        history=selected_history
                    )

                    rewrite_metrics = trace.get(
                        "rewrite_metrics", {}
                    )

                    print(
                        "Standalone question:",
                        trace["rewritten_question"]
                    )
            except Exception as error:
                print(
                    f"Grounded request failed: "
                    f"{type(error).__name__}"
                )
                continue

            print(answer)

            print("Retrieved evidence:")

            for rank, chunk in enumerate(retrieved, 1):
                print(
                    rank,
                    chunk["citation"],
                    chunk["similarity"]
                )

        else:
            answer, metrics = stream_reply(
                provider,
                model,
                context["messages"],
                max_tokens=max_output,
                on_text=lambda text: print(
                    text, end="", flush=True
                ),
            )

        print()

        if (
            metrics["status"] == "success"
            and (
                not rag
                or metrics.get("answer_status")
                in ("answered", "abstained")
            )
        ):

            history.extend([
                {
                    "role": "user",
                    "content": question,
                },
                {
                    "role": "assistant",
                    "content": answer,
                },
            ])

        else:
            print(
                "Warning: Response was not complete. "
                "This turn was not added to history."
            )

        running_input += (
            (metrics["input_tokens"] or 0)
            + (rewrite_metrics.get("input_tokens") or 0)
        )

        running_output += (
            (metrics["output_tokens"] or 0)
            + (rewrite_metrics.get("output_tokens") or 0)
        )

        rewrite_usage_unknown = (
            bool(rewrite_metrics.get("request_id"))
            and not rewrite_metrics.get("usage_complete")
        )

        if not metrics["usage_complete"] or rewrite_usage_unknown:
            unknown_usage_turns += 1

        metrics.update({
            "session_id": session_id,
            "turn": turn,
            "estimated_input_tokens": (
                context["estimated_input_tokens"]
            ),
            "dropped_turns": context["dropped_turns"],
            "running_input_tokens": running_input,
            "running_output_tokens": running_output,
            "running_total_tokens": (
                running_input + running_output
            ),
            "unknown_usage_turns": unknown_usage_turns,
        })

        print_footer(metrics)

        try:
            record_metrics(metrics)

        except OSError:
            print("Unable to persist metrics.")
            return 1
