import pytest

from app.core.exceptions import Invalid
from app.items import products


def test_normalize_strips_accents_and_case():
    assert products.normalize("  Café   Pilão ") == "cafe pilao"


def test_checks():
    assert products.check_section("padaria") == "padaria"
    assert products.check_unit("kg") == "kg"
    with pytest.raises(Invalid):
        products.check_section("x")
    with pytest.raises(Invalid):
        products.check_unit("x")


def test_alias_pointing_nowhere_and_blank_aliases(h):
    h.put("ALIAS#ghost", product_id="missing")
    p = products.resolve_product(h, "ghost", aliases=["", "  "])
    assert p["name"] == "ghost" and h.get(f"PRODUCT#{p['id']}")
