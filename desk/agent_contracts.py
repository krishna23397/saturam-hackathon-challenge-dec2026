"""CH07 strict tool argument contracts."""

from pydantic import Field
from desk.tool_contracts import StrictContract


class DelayedOrderArguments(StrictContract):
    customer: str = Field(
        min_length=1,
        max_length=150
    )

    min_delay_days: int = Field(
        default=5,
        ge=0,
        le=3650
    )


class DraftEmailArguments(StrictContract):
    to: str = Field(
        min_length=1,
        max_length=200
    )

    subject: str = Field(
        min_length=1,
        max_length=250
    )

    body: str = Field(
        min_length=1,
        max_length=2500
    )
