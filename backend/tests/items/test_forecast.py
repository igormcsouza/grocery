"""The open list's forecast for connected apps and the version that moves with it (ADR-028)."""

from app.items import service as items_service
from app.prices import service as prices
from tests.helpers import TODAY, add, set_checked, update_items


def forecast(h):
    return items_service.forecast(h, TODAY)


def test_only_items_still_to_buy_count_and_unpriced_ones_are_reported(h):
    assert forecast(h) == {"estimate": 0, "items": 0, "items_without_price": 0, "spending_version": 0, "updated_at": None}
    a, b, _, _ = add(
        h, "1",
        {"name": "arroz", "unit_price": 2000, "quantity": 2},
        {"name": "feijão", "unit_price": 1000},
        {"name": "pão"},
        {"name": "sorvete", "unit_price": 900, "extra": True},
    )  # fmt: skip
    f = forecast(h)
    assert (f["estimate"], f["items"], f["items_without_price"]) == (5000, 3, 1)  # extras are not on the list
    set_checked(h, [{"id": a["id"], "checked": True}])
    assert (forecast(h)["estimate"], forecast(h)["items"]) == (1000, 2)  # ticked is already in the cart


def test_every_change_to_the_list_or_its_prices_moves_the_version(h):
    def moved(change):
        before = forecast(h)["spending_version"]
        change()
        assert forecast(h)["spending_version"] > before

    item = add(h, "1", {"name": "arroz", "unit_price": 2000})[0]
    moved(lambda: add(h, "2", {"name": "leite"}))
    moved(lambda: update_items(h, [{"id": item["id"], "unit_price": 2500}]))
    moved(lambda: set_checked(h, [{"id": item["id"], "checked": True}]))
    moved(lambda: prices.save_price_quote(h, "leite", "un", 500, "https://x.test", TODAY))
    moved(lambda: items_service.remove_items(h, [item["id"]]))
    assert forecast(h)["updated_at"].endswith("Z")
    before = forecast(h)["spending_version"]
    set_checked(h, [{"id": "gone", "checked": True}])  # a conflict changes nothing
    add(h, "2", {"name": "leite"})  # a retry adds nothing
    x = add(h, "9", {"name": "x"})[0]["id"]
    update_items(h, [{"id": x}])  # no fields, no change
    assert forecast(h)["spending_version"] == before + 1  # only the add of "x"
