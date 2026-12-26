from typing import Any

from pydantic import BaseModel


class ReceiptLine(BaseModel):
    """One receipt line; prices are integer centavos, checked by the service (400 with a reason)."""

    code: str | None = None
    description: str
    quantity: int | float | str
    unit: str = "un"
    unit_price: int | float | str
    total: int | float | str


class QrIn(BaseModel):
    url: str


class LinesIn(BaseModel):
    lines: list[ReceiptLine]
    total: int | None = None
    key: str | None = None


class ReviewIn(BaseModel):
    alias_map: dict[str, str] | None = None


class ReceiptOut(BaseModel):
    key: str
    source: str
    status: str
    lines: list[dict[str, Any]]
    total: int | None = None
    warnings: list[str]
    date: str
    purchased_on: str | None = None
    paid_credit: int | None = None
    trip_id: str | None = None
    duplicate: bool | None = None


class ReceiptSummary(BaseModel):
    key: str
    date: str
    total: int | None
    lines: int
    source: str
    warnings: list[str]


class ReviewOut(BaseModel):
    receipt: dict[str, Any]
    lines: list[dict[str, Any]]
    unticked_on_receipt: list[str]
    ticked_missing_from_receipt: list[str]
    unmatched_lines: list[int]
