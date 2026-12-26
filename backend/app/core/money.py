"""Money and quantity primitives. Money is integer centavos, quantities are Decimal."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.exceptions import Invalid


def parse_quantity(v: Any) -> Decimal:
    try:
        d = Decimal(str(v))
    except Exception:
        raise Invalid("quantity must be a number") from None
    if not d.is_finite() or d <= 0:
        raise Invalid("quantity must be greater than zero")
    return d


def parse_centavos(v: Any, field: str = "unit_price") -> int | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise Invalid(f"{field} must be a whole number of centavos")
    return v


def line_total(quantity: Decimal, unit_price: int) -> int:
    return int((quantity * unit_price).quantize(Decimal(1), rounding=ROUND_HALF_UP))
