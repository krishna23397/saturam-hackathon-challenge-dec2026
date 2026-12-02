"""Strict input contracts for CH06 business tools."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictContract(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True
    )


class OrderArguments(StrictContract):
    order_id: str = Field(
        pattern=r"^MS-[0-9]{5}$",
        description="Exact Meridian order identifier."
    )


class StockArguments(StrictContract):
    sku: str = Field(
        pattern=r"^MS-[A-Z]+-[0-9]{4}$",
        max_length=40,
        description="Exact product SKU."
    )


class CatalogFilters(StrictContract):
    category: str | None = Field(
        default=None, max_length=80
    )
    min_price: int | None = Field(
        default=None, ge=0, le=1000000000
    )
    max_price: int | None = Field(
        default=None, ge=0, le=1000000000
    )
    in_stock: bool | None = None
    limit: int = Field(default=10, ge=1, le=20)

    @model_validator(mode="after")
    def validate_price_range(self):
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("Invalid price range")
        return self


class CatalogArguments(StrictContract):
    query: str = Field(
        max_length=200,
        description="Product keywords or exact SKU."
    )
    filters: CatalogFilters = Field(
        default_factory=CatalogFilters
    )


class CalculationArguments(StrictContract):
    expression: str = Field(
        min_length=1,
        max_length=200,
        description="Arithmetic expression using + - * /."
    )


class PolicyArguments(StrictContract):
    query: str = Field(
        min_length=1,
        max_length=500,
        description="Business policy question."
    )
