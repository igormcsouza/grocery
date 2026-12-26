import pytest

from app.core.exceptions import Invalid
from app.items import service as items_service
from app.prices import service as prices_service
from tests.helpers import TODAY, add, line, receipt


def test_price_estimates_from_receipts_fill_extras(h):
    receipt(h, "k1", [line("leite", 500)], "2026-11-01")
    it = add(h, "1", {"name": "leite"})[0]
    assert it["effective_price"] == 500 and it["price_source"] == "receipt" and it["price_range"] == [500, 500]
    extra = add(h, "2", {"name": "leite", "extra": True})[0]
    assert extra["unit_price"] == 500  # last known price filled in


def test_web_quote_then_receipt_wins(h):
    q = prices_service.save_price_quote(h, "queijo", "kg", 4000, "https://x.example", TODAY)
    assert q["source"] == "web"
    it = add(h, "1", {"name": "queijo", "unit": "kg"})[0]
    assert it["price_source"] == "web"
    with pytest.raises(Invalid):
        prices_service.save_price_quote(h, "queijo", "kg", -5, "https://x", TODAY)


def test_receipt_price_in_un_prices_an_item_listed_in_pacote(h):
    receipt(h, "k9", [line("café", 1590)], "2026-11-20")
    it = add(h, "p1", {"name": "café", "unit": "pacote"})[0]
    assert it["effective_price"] == 1590 and it["price_source"] == "receipt"


def test_price_estimates_flag_a_match_in_another_unit_as_approximate(h):
    receipt(h, "ap1", [line("café", 1590)], "2026-11-20")
    exact = add(h, "a1", {"name": "café", "unit": "un"})[0]
    assert exact["price_approx"] is False
    items_service.remove_items(h, [exact["id"]])
    again = add(h, "a3", {"name": "café", "unit": "pacote"})[0]
    assert again["effective_price"] == 1590 and again["price_approx"] is True
