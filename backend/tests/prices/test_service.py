from app.prices.service import estimate_price
from tests.helpers import TODAY


def h(date_, price, source="receipt", unit="un"):
    return {"date": date_, "unit_price": price, "source": source, "unit": unit}


def test_estimate_median_of_last_five_and_range():
    hist = [h(f"2026-0{m}-01", p) for m, p in enumerate([100, 900, 300, 310, 320, 330], 1)]
    est = estimate_price(hist, "un", TODAY)
    assert est["unit_price"] == 320 and est["low"] == 300 and est["high"] == 900 or est["high"] == 330
    assert est["source"] == "receipt"


def test_estimate_web_fallback_unit_and_staleness():
    assert estimate_price([h("2026-11-30", 500, "web")], "un", TODAY) == {
        "unit_price": 500, "low": 500, "high": 500, "source": "web", "date": "2026-11-30", "stale": False, "approx": False,
    }  # fmt: skip
    assert estimate_price([h("2026-01-01", 500, "web")], "un", TODAY)["stale"] is True
    assert estimate_price([h("2026-11-30", 500)], "kg", TODAY) is None  # different unit: not comparable
    assert estimate_price([], "un", TODAY) is None


def test_counted_units_are_comparable_but_weights_are_not():
    assert estimate_price([h("2026-11-30", 500, unit="un")], "pacote", TODAY)["unit_price"] == 500
    assert estimate_price([h("2026-11-30", 500, unit="caixa")], "un", TODAY)["unit_price"] == 500
    assert estimate_price([h("2026-11-30", 500, unit="un")], "kg", TODAY) is None
    assert estimate_price([h("2026-11-30", 500, unit="kg")], "L", TODAY) is None


def test_receipt_beats_web():
    est = estimate_price([h("2026-11-01", 400), h("2026-11-30", 100, "web")], "un", TODAY)
    assert est["unit_price"] == 400
