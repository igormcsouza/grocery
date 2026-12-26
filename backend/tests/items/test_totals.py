from app.items.totals import totals


def item(q, price, checked=False, extra=False):
    return {"quantity": q, "effective_price": price, "checked": checked, "extra": extra}


def test_totals_four_numbers_and_missing_prices():
    t = totals([item(2, 500, True), item(1, 300), item(1, 1000, True, True), item(1, None), item(1, None, True)])
    assert t == {
        "full_list": 1300,
        "ticked_list": 1000,
        "ticked_extras": 1000,
        "in_cart": 2000,
        "missing_price": 2,
        "missing_price_in_cart": 1,
    }


def test_totals_decimal_quantity():
    assert totals([item(0.75, 1000, True)])["in_cart"] == 750
