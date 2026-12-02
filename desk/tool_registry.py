"""Allowlisted business tools and model-facing schemas."""

from desk import business_tools as tools
from desk.tool_contracts import (
    OrderArguments,
    StockArguments,
    CatalogArguments,
    CalculationArguments,
    PolicyArguments,
)


REGISTRY = {
    "get_order": (
        OrderArguments,
        tools.get_order,
        "Retrieve an existing order by exact order ID. "
        "Use for status, carrier, dates, total and line items. "
        "Does not search orders by customer or modify orders."
    ),
    "check_stock": (
        StockArguments,
        tools.check_stock,
        "Check recorded inventory for an exact product SKU. "
        "Returns quantity and reference unit price. "
        "Does not reserve stock or guarantee fulfilment."
    ),
    "search_catalog": (
        CatalogArguments,
        tools.search_catalog,
        "Find products by keywords, SKU, category, price "
        "range and stock availability. Use an empty query "
        "for filter-only searches. Returns bounded results."
    ),
    "calculate": (
        CalculationArguments,
        tools.calculate,
        "Calculate arithmetic accurately using Decimal. "
        "Use for prices, discounts, quantities and totals. "
        "Supports addition, subtraction, multiplication, "
        "division and parentheses. No arbitrary code."
    ),
    "search_policies": (
        PolicyArguments,
        tools.search_policies,
        "Retrieve cited business policy evidence for "
        "returns, refunds, shipping, warranty, cancellation "
        "and other policy questions. Does not retrieve "
        "actual order status or execute business actions."
    ),
}


def get_tool_definitions():
    """Return OpenAI Responses API function definitions."""

    return [
        {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": contract.model_json_schema(),
            "strict": False
        }
        for name, (contract, _, description)
        in REGISTRY.items()
    ]
