"""Products and their aliases: what a name or a receipt text resolves to."""

import contextlib
import unicodedata
import uuid
from typing import Any

from app.core.db import Household
from app.core.exceptions import Invalid
from app.items.constants import SECTIONS, UNITS


def normalize(text: str) -> str:
    """Alias key: lowercase, no accents, single spaces."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


def check_section(section: str) -> str:
    if section not in SECTIONS:
        raise Invalid(f"section must be one of {', '.join(SECTIONS)}")
    return section


def check_unit(unit: str) -> str:
    if unit not in UNITS:
        raise Invalid(f"unit must be one of {', '.join(UNITS)}")
    return unit


def resolve_product(
    h: Household, name: str, section: str | None = None, unit: str = "un", aliases: list[str] | None = None
) -> dict[str, Any]:
    """The product for a name or alias, created when new. Extra aliases never steal an existing name."""
    key = normalize(name)
    if not key:
        raise Invalid("name is required")
    row = h.get(f"ALIAS#{key}")
    if row:
        product = h.get(f"PRODUCT#{row['product_id']}")
        if product:
            add_aliases(h, product["id"], aliases or [])
            return product
    pid = uuid.uuid4().hex
    product = h.put(
        f"PRODUCT#{pid}", id=pid, name=name.strip(), section=check_section(section or "outros"), unit=check_unit(unit)
    )
    add_aliases(h, pid, [name, *(aliases or [])])
    return product


def add_aliases(h: Household, pid: str, names: list[str]) -> None:
    for n in names:
        key = normalize(n)
        if key:
            with contextlib.suppress(h.conditional_failed):
                h.t.put_item(
                    Item={"PK": h.pk, "SK": f"ALIAS#{key}", "product_id": pid},
                    ConditionExpression="attribute_not_exists(PK)",
                )


def match_alias(h: Household, text: Any) -> str | None:
    """The product id an alias text (name, receipt description or code) points at."""
    if text and (row := h.get(f"ALIAS#{normalize(str(text))}")):
        return row["product_id"]
    return None
