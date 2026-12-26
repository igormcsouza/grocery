from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CloseIn(BaseModel):
    receipt_key: str | None = None
    market: str | None = None
    total_paid: int | None = None
    bought_item_ids: list[str] | None = None
    confirm_ticked: list[str] | None = None
    leftovers: dict[str, str] | None = None
    keep_all: bool = False
    not_bought_item_ids: list[str] | None = None
    paid_credit: int | None = None


class ForgotIn(BaseModel):
    items: list[str] = []


class PaymentIn(BaseModel):
    paid_credit: int


class TripOut(BaseModel):
    id: str
    status: str
    market: str | None = None
    closed_at: str
    purchased_on: str
    estimate: int
    total_paid: int | None = None
    paid_cash: int
    paid_credit: int
    receipt_key: str | None = None
    items: list[dict[str, Any]]
    forgot: list[str] | None = None


class UntickedItem(BaseModel):
    id: str
    name: str


class CloseOut(BaseModel):
    """`closed` carries the trip; `needs_review` and `needs_leftover_decision` carry the questions to answer."""

    status: str
    trip: TripOut | None = None
    duplicate: bool | None = None
    ask: str | None = None
    ask_payment: str | None = None
    unticked_on_receipt: list[str] | None = None
    ticked_missing_from_receipt: list[str] | None = None
    unticked: list[UntickedItem] | None = None


class TripSummary(BaseModel):
    id: str
    closed_at: str
    purchased_on: str
    market: str | None
    total_paid: int | None
    paid_cash: int
    paid_credit: int
    receipt_key: str | None
    forgot: list[str] | None


class ForgotOut(BaseModel):
    forgot: list[str]
    added: list[str]


class SpendingTrip(BaseModel):
    id: str
    date: str
    market: str | None
    total_paid: int | None
    paid_cash: int
    paid_credit: int


class SpendingOut(BaseModel):
    forgot_nothing: int
    forgot_something: int
    forgot_unanswered: int
    start: str
    end: str
    trips: int
    total_paid: int
    paid_cash: int
    paid_credit: int
    trips_without_total: int
    last_purchase_on: str | None
    by_trip: list[SpendingTrip]


class MonthlySpendingOut(BaseModel):
    """What a connected app gets: totals only, no trips, markets or items. Money is integer centavos."""

    month: str
    total_paid: int
    paid_cash: int
    paid_credit: int
    trips: int
    trips_without_total: int
    last_purchase_on: str | None
    spending_version: int
    updated_at: str | None


class SpendingRangeOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: str = Field(alias="from")
    to: str
    months: list[MonthlySpendingOut]
    spending_version: int
    updated_at: str | None
