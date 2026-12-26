from datetime import date, timedelta

import pytest

from app.core.exceptions import Conflict, Invalid, NotFound
from app.items import service as items_service
from app.items.constants import SECTIONS
from app.prices import service as prices_service
from tests import helpers as hp
from tests.helpers import TODAY, add, closed_trip, line, receipt


def test_alias_resolves_english_and_portuguese_to_one_product(h):
    a = add(h, "1", {"name": "café", "section": "mercearia", "aliases": ["coffee"]})
    assert a[0]["name"] == "café"
    assert add(h, "2", {"name": "Coffee"})[0]["status"] == "already_listed"
    assert add(h, "3", {"name": "CAFE"})[0]["status"] == "already_listed"


def test_add_is_idempotent_by_operation(h):
    first = add(h, "op", {"name": "leite", "quantity": 2, "unit": "L"})
    again = add(h, "op", {"name": "leite", "quantity": 2, "unit": "L"})
    assert first[0]["id"] == again[0]["id"]
    assert len(items_service.live_items(h)) == 1


def test_add_validates(h):
    with pytest.raises(Invalid):
        hp.add_items(h, "", [], TODAY)
    for bad in (
        {"name": "x", "unit": "dúzia"},
        {"name": "x", "quantity": 0},
        {"name": "x", "quantity": "abc"},
        {"name": "x", "unit_price": 1.5},
        {"name": " "},
        {"name": "x", "section": "?"},
    ):
        with pytest.raises(Invalid):
            add(h, "v", bad)


def test_extra_starts_ticked_and_is_not_in_full_list(h):
    add(h, "1", {"name": "pão", "quantity": 2, "unit_price": 100})
    add(h, "2", {"name": "chiclete", "unit_price": 50, "extra": True})
    t = items_service.get_list(h, TODAY)["totals"]
    assert t["full_list"] == 200 and t["ticked_extras"] == 50 and t["ticked_list"] == 0 and t["in_cart"] == 50
    assert [x["extra"] for s in items_service.get_list(h, TODAY)["sections"] for x in s["items"] if x["name"] == "chiclete"] == [
        True
    ]


def test_sections_grouped_in_order_and_remaining(h):
    add(
        h,
        "1",
        {"name": "sabão", "section": "limpeza"},
        {"name": "banana", "section": "hortifruti"},
        {"name": "pão", "section": "padaria"},
    )
    lst = items_service.get_list(h, TODAY)
    assert [s["name"] for s in lst["sections"]] == ["hortifruti", "padaria", "limpeza"]
    assert sorted(lst["remaining"]) == ["banana", "pão", "sabão"]
    items_service.set_section_order(h, ["limpeza", *[s for s in SECTIONS if s != "limpeza"]])
    assert items_service.get_list(h, TODAY)["sections"][0]["name"] == "limpeza"
    with pytest.raises(Invalid):
        items_service.set_section_order(h, ["limpeza"])


def test_update_items_and_version_conflict(h):
    it = add(h, "1", {"name": "arroz", "quantity": 1})[0]
    up = hp.update_items(h, [{"id": it["id"], "quantity": 3, "unit_price": 700, "section": "mercearia"}], TODAY)[0]
    assert up["quantity"] == 3 and up["effective_price"] == 700 and up["price_source"] == "typed" and up["qty_rev"] == 2
    assert hp.update_items(h, [{"id": it["id"]}], TODAY)[0]["quantity"] == 3
    cleared = hp.update_items(h, [{"id": it["id"], "unit_price": None}], TODAY)[0]
    assert cleared["effective_price"] is None
    renamed = hp.update_items(h, [{"id": it["id"], "name": "arroz integral"}], TODAY)[0]
    assert renamed["name"] == "arroz integral"
    with pytest.raises(Conflict):
        hp.update_items(h, [{"id": it["id"], "quantity": 9, "expected_version": 1}], TODAY)
    with pytest.raises(NotFound):
        hp.update_items(h, [{"id": "nope", "quantity": 1}], TODAY)


def test_tick_offline_conflicts(h):
    a = add(h, "1", {"name": "ovos"}, {"name": "sal"})
    assert hp.set_checked(h, [{"id": a[0]["id"], "checked": True}]) == [{"id": a[0]["id"], "status": "ok", "checked": True}]
    hp.set_checked(h, [{"id": a[0]["id"], "checked": True}])  # repeated send: no extra effect
    hp.update_items(h, [{"id": a[1]["id"], "quantity": 2}], TODAY)
    items_service.remove_items(h, [a[0]["id"]])
    res = hp.set_checked(h, [{"id": a[0]["id"], "checked": False}, {"id": a[1]["id"], "checked": True, "base_qty_rev": 1}])
    assert res[0]["reason"] == "removed" and res[1]["reason"] == "quantity_changed" and res[1]["quantity"] == 2


def test_another_members_item_survives_a_concurrent_tick(h):
    a = add(h, "1", {"name": "ovos"})[0]
    add(h, "2", {"name": "sal"})  # added by someone else meanwhile
    hp.set_checked(h, [{"id": a["id"], "checked": True}])
    assert len(items_service.live_items(h)) == 2


def test_suggestions_rule_confirm_and_dismiss(h):
    day = date(2026, 9, 1)
    for n in range(4):  # bought weekly, last 8 weeks... the last one 2026-09-22
        receipt(h, f"c{n}", [line("café", 1500)], (day + timedelta(days=7 * n)).isoformat())
    sug = items_service.get_list(h, TODAY)["suggestions"]
    assert [s["name"] for s in sug] == ["café"]
    added = items_service.confirm_suggestion(h, sug[0]["product_id"], "sg", TODAY)
    assert added[0]["name"] == "café" and items_service.get_list(h, TODAY)["suggestions"] == []  # already listed: skipped
    items_service.remove_items(h, [added[0]["id"]])
    items_service.dismiss_suggestion(h, sug[0]["product_id"], TODAY)
    assert items_service.get_list(h, TODAY)["suggestions"] == []
    for call in (
        lambda: items_service.confirm_suggestion(h, "nope", "o", TODAY),
        lambda: items_service.dismiss_suggestion(h, "nope", TODAY),
    ):
        with pytest.raises(NotFound):
            call()


def test_item_views_are_json_ready_and_hide_storage_keys(h):
    added = add(h, "v1", {"name": "banana", "quantity": 1.5, "unit": "kg"})
    retried = add(h, "v1", {"name": "banana", "quantity": 1.5, "unit": "kg"})
    updated = hp.update_items(h, [{"id": added[0]["id"], "quantity": 2}], TODAY)
    listed = items_service.get_list(h, TODAY)["sections"][0]["items"]
    for view in (added[0], retried[0], updated[0], listed[0]):
        assert "PK" not in view and "SK" not in view
        assert isinstance(view["quantity"], (int, float)) and isinstance(view["version"], int)
    assert added[0]["quantity"] == 1.5 and updated[0]["quantity"] == 2


def test_removing_an_item_you_added_leaves_no_trace(h):
    it = add(h, "r1", {"name": "caqui", "aliases": ["persimmon"]})[0]
    items_service.remove_items(h, [it["id"]])
    assert h.query("ITEM#") == [] and h.query("PRODUCT#") == [] and h.query("ALIAS#") == []
    assert hp.set_checked(h, [{"id": it["id"], "checked": True}])[0]["reason"] == "removed"
    assert add(h, "r2", {"name": "persimmon"})[0]["name"] == "persimmon"  # the old alias no longer points anywhere


def test_removing_keeps_a_product_that_is_still_needed(h):
    bought = closed_trip(h, "k1")  # café has a purchase history
    again = add(h, "r3", {"name": "café", "unit": "pacote"})[0]
    items_service.remove_items(h, [again["id"]])
    assert len(h.query("PRODUCT#")) == 1 and h.query("ALIAS#")
    extra = add(h, "r4", {"name": "café", "unit": "pacote"}, {"name": "café", "extra": True})  # listed twice (item + extra)
    items_service.remove_items(h, [extra[1]["id"]])
    assert len(items_service.live_items(h)) == 1  # the other café keeps the product alive
    assert bought["receipt_key"] == "k1"


def test_a_different_item_is_never_swallowed_by_a_reused_operation_id(h):
    first = add(h, "same-op", {"name": "tomate"})
    retry = add(h, "same-op", {"name": "tomate"})
    other = add(
        h, "same-op", {"name": "cebola"}
    )  # the save of "tomate" succeeded, the user then adds "cebola" with the stale op id
    assert first[0]["id"] == retry[0]["id"] and other[0]["id"] != first[0]["id"]
    assert sorted(i["name"] for i in items_service.live_items(h)) == ["cebola", "tomate"]


def test_views_carry_the_price_date_and_range(h):
    receipt(h, "pd1", [line("arroz", 2000)], "2026-11-10")
    receipt(h, "pd2", [line("arroz", 2400)], "2026-11-25")
    v = add(h, "pd3", {"name": "arroz"})[0]
    assert v["price_date"] == "2026-11-25" and v["price_range"] == [2000, 2400] and v["effective_price"] == 2200
    assert add(h, "pd4", {"name": "feijão", "unit_price": 900})[0]["price_date"] is None


def test_update_unit_only_and_remove_unknown(h):
    it = hp.add_items(h, "u1", [{"name": "arroz"}], TODAY)[0]
    assert hp.update_items(h, [{"id": it["id"], "unit": "kg"}], TODAY)[0]["unit"] == "kg"
    assert items_service.remove_items(h, ["nope"]) == ["nope"]
    with pytest.raises(NotFound):
        hp.update_items(h, [{"id": "nope", "unit": "kg"}], TODAY)
    with pytest.raises(Invalid):
        hp.update_items(h, [{"id": it["id"], "unit": "x"}], TODAY)


def test_web_quotes_are_not_purchases(h):
    for i in range(5):
        prices_service.save_price_quote(h, "queijo", "kg", 4000 + i, "https://x.example", date(2026, 8, 1 + 7 * i))
    assert items_service.get_list(h, TODAY)["suggestions"] == []
