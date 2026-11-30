"""Challenge 3: enterprise extraction data contracts."""

from datetime import date
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


Intent = Literal[
    "order",
    "status",
    "complaint",
    "return",
    "other",
]

Urgency = Literal[
    "low",
    "normal",
    "high",
    "critical",
    "unspecified",
]


class StrictModel(BaseModel):
    """Reject unexpected fields and silent type conversion."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )


class LineItem(StrictModel):
    """Product and quantity information from a request."""

    sku: str | None
    description: str | None
    quantity: int | None
    unit: str | None

    request_type: Literal[
        "order",
        "quotation",
        "return",
        "other",
    ]

    @model_validator(mode="after")
    def validate_item(self):

        if not (
            (self.sku and self.sku.strip())
            or
            (self.description and self.description.strip())
        ):
            raise ValueError(
                "SKU or product description is required"
            )

        if self.quantity is not None:
            if self.quantity <= 0:
                raise ValueError(
                    "Quantity must be positive"
                )

        return self


class OrderRequest(StrictModel):
    """Structured representation of a customer email."""

    customer: str | None

    intent: Intent

    additional_intents: list[Intent]

    other_request_types: list[
        Literal["quotation", "general_enquiry"]
    ]

    line_items: list[LineItem]

    order_references: list[str]

    requested_date: str | None

    urgency: Urgency

    confidence: float = Field(
        description=(
            "Model-reported confidence between 0 and 1. "
            "Not independently verified accuracy."
        )
    )

    @field_validator("confidence")
    @classmethod
    def validate_confidence(cls, value):

        if not 0 <= value <= 1:
            raise ValueError(
                "Confidence must be between 0 and 1"
            )

        return value

    @field_validator("requested_date")
    @classmethod
    def validate_requested_date(cls, value):

        if value is not None:
            parsed = date.fromisoformat(value)

            if parsed.isoformat() != value:
                raise ValueError(
                    "Date must use YYYY-MM-DD format"
                )

        return value

    @model_validator(mode="after")
    def validate_business_rules(self):

        if self.intent in self.additional_intents:
            raise ValueError(
                "Primary intent cannot be repeated"
            )

        if len(self.additional_intents) != len(
            set(self.additional_intents)
        ):
            raise ValueError(
                "Additional intents must be unique"
            )

        if len(self.order_references) != len(
            set(self.order_references)
        ):
            raise ValueError(
                "Order references must be unique"
            )

        intents = {
            self.intent,
            *self.additional_intents,
        }

        if self.other_request_types and "other" not in intents:
            raise ValueError(
                "Other request types require other intent"
            )

        if len(self.other_request_types) != len(
            set(self.other_request_types)
        ):
            raise ValueError(
                "Other request types must be unique"
            )

        for item in self.line_items:

            if item.request_type == "order":
                if "order" not in intents:
                    raise ValueError(
                        "Order line requires order intent"
                    )

            if item.request_type == "quotation":
                if (
                    "other" not in intents
                    or "quotation" not in self.other_request_types
                ):
                    raise ValueError(
                        "Quotation line requires quotation intent"
                    )

            if item.request_type == "return":
                if "return" not in intents:
                    raise ValueError(
                        "Return line requires return intent"
                    )

        return self
