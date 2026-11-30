"""Conversation history and local context budgeting."""

import math


def estimate_tokens(text):
    """Approximate token count without an API call."""
    return math.ceil(len(text.encode("utf-8")) / 3)


def context_tokens(system_prompt, messages):
    """Estimate the complete input context size."""
    return (
        estimate_tokens(system_prompt)
        + 8
        + sum(
            estimate_tokens(message["content"]) + 8
            for message in messages
        )
    )


def select_context(
    system_prompt,
    history,
    question,
    budget=4096,
    pin_first=False,
):
    """Retain recent complete turns within the estimated budget."""

    if budget <= 0:
        raise ValueError("Context budget must be positive")

    if len(history) % 2:
        raise ValueError("History must contain complete turns")

    for index, message in enumerate(history):
        expected = "user" if index % 2 == 0 else "assistant"

        if message.get("role") != expected:
            raise ValueError("Invalid conversation history")

    latest = {"role": "user", "content": question}

    if context_tokens(system_prompt, [latest]) > budget:
        raise ValueError(
            "Question exceeds the context budget"
        )

    pairs = [
        history[index:index + 2]
        for index in range(0, len(history), 2)
    ]

    pinned = []

    if pin_first and pairs:
        pinned = pairs.pop(0)

    def assemble():
        return (
            pinned
            + [message for pair in pairs for message in pair]
            + [latest]
        )

    while (
        pairs
        and context_tokens(system_prompt, assemble()) > budget
    ):
        pairs.pop(0)

    selected = assemble()

    if context_tokens(system_prompt, selected) > budget:
        raise ValueError(
            "Pinned context and question exceed budget"
        )

    dropped_turns = (
        len(history) - (len(selected) - 1)
    ) // 2

    return {
        "messages": selected,
        "estimated_input_tokens": context_tokens(
            system_prompt, selected
        ),
        "dropped_turns": dropped_turns,
    }
