"""Extended tool registry for CH07."""

from desk.tool_registry import REGISTRY
from desk.agent_tools import (
    find_delayed_orders,
    draft_email,
)
from desk.agent_contracts import (
    DelayedOrderArguments,
    DraftEmailArguments,
)


AGENT_REGISTRY = {
    **REGISTRY,

    "find_delayed_orders": (
        DelayedOrderArguments,
        find_delayed_orders,
        "Discover delayed orders by exact customer "
        "name and an exclusive overdue threshold. Returns orders strictly greater than min_delay_days. For more than 5 days, pass 5, not 6. Returns order "
        "IDs and delay details. Use get_order for "
        "line items and check_stock for inventory."
    ),

    "draft_email": (
        DraftEmailArguments,
        draft_email,
        "Save a local email draft without sending it. "
        "Use verified order facts and policy evidence. "
        "Use a customer name if an email address is "
        "unavailable. Never invent email addresses, "
        "delivery promises or stock reservations."
    ),
}


def get_agent_tool_definitions():
    return [
        {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": contract.model_json_schema(),
            "strict": False,
        }
        for name, (contract, _, description)
        in AGENT_REGISTRY.items()
    ]
