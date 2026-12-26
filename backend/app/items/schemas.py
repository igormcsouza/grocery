from pydantic import BaseModel, Field


class ItemSpec(BaseModel):
    """An item to add. Quantity and price are checked by the service (400 with a reason), not by the schema."""

    name: str
    quantity: int | float | str = 1
    unit: str = "un"
    unit_price: int | float | str | None = Field(None, description="integer centavos")
    section: str | None = None
    aliases: list[str] | None = None
    extra: bool = False


class ItemUpdate(BaseModel):
    """Only the fields that are sent change; `unit_price: null` clears the price."""

    id: str
    name: str | None = None
    section: str | None = None
    quantity: int | float | str | None = None
    unit: str | None = None
    unit_price: int | float | str | None = None
    expected_version: int | None = None


class CheckChange(BaseModel):
    id: str
    checked: bool
    base_qty_rev: int | None = None


class AddIn(BaseModel):
    operation_id: str
    items: list[ItemSpec]


class UpdateIn(BaseModel):
    updates: list[ItemUpdate]


class IdsIn(BaseModel):
    ids: list[str]


class CheckIn(BaseModel):
    changes: list[CheckChange]


class OpIn(BaseModel):
    operation_id: str


class OrderIn(BaseModel):
    order: list[str]


class ItemOut(BaseModel):
    """A list item with its price facts. An `already_listed` answer to an add carries only `name` and `status`."""

    name: str
    status: str | None = None
    id: str | None = None
    product_id: str | None = None
    section: str | None = None
    quantity: int | float | None = None
    unit: str | None = None
    checked: bool | None = None
    extra: bool | None = None
    version: int | None = None
    qty_rev: int | None = None
    deleted: bool | None = None
    unit_price: int | None = None
    effective_price: int | None = None
    price_source: str | None = None
    price_range: list[int] | None = None
    price_stale: bool | None = None
    price_approx: bool | None = None
    price_date: str | None = None


class CheckResult(BaseModel):
    id: str
    status: str
    checked: bool | None = None
    reason: str | None = None
    quantity: int | float | None = None


class SectionOut(BaseModel):
    name: str
    items: list[ItemOut]


class Totals(BaseModel):
    full_list: int
    ticked_list: int
    ticked_extras: int
    in_cart: int
    missing_price: int
    missing_price_in_cart: int


class SuggestionOut(BaseModel):
    product_id: str
    name: str
    days_since_last: int
    typical_interval_days: float
    purchases: int


class ListOut(BaseModel):
    sections: list[SectionOut]
    totals: Totals
    remaining: list[str]
    suggestions: list[SuggestionOut]


class ForecastOut(BaseModel):
    """What a connected app gets: the open list's expected cost, nothing about the items. Money is integer centavos."""

    estimate: int
    items: int
    items_without_price: int
    spending_version: int
    updated_at: str | None
