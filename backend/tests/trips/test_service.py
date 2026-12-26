import pytest

from app.core.exceptions import NotFound
from app.items import service as items_service
from app.receipts import service as receipts_service
from app.trips import service as trips_service
from tests import helpers as hp
from tests.helpers import TODAY, add, closed_trip, line


def test_close_trip_flow_mismatches_then_leftovers(h):
    items = add(h, "1", {"name": "pão"}, {"name": "leite"}, {"name": "sal"})
    pao, leite, sal = (i["id"] for i in items)
    hp.set_checked(h, [{"id": pao, "checked": True}, {"id": sal, "checked": True}])
    hp.store_receipt(h, "r", "photo", [line("PAO", 100), line("LEITE", 500), line("BALA", 50)], 650, TODAY)
    receipts_service.review_receipt(h, "r", {"PAO": "pão", "LEITE": "leite"})
    rev = receipts_service.review_receipt(h, "r")
    assert rev["unticked_on_receipt"] == [leite] and rev["ticked_missing_from_receipt"] == [sal] and rev["unmatched_lines"] == [2]
    needs = trips_service.close_trip(h, TODAY, "r")
    assert needs == {"status": "needs_review", "unticked_on_receipt": [leite], "ticked_missing_from_receipt": [sal]}
    lo = trips_service.close_trip(h, TODAY, "r", bought_item_ids=[leite], confirm_ticked=[sal])
    assert lo["status"] == "closed"  # everything is ticked now: no leftovers to ask about
    assert lo["trip"]["total_paid"] == 650 and lo["ask"] == "Esqueceu algo?"
    assert items_service.live_items(h) == []
    assert trips_service.close_trip(h, TODAY, "r")["duplicate"] is True  # closing twice changes nothing
    names = {h.get(f"PRODUCT#{p['product_id']}")["name"] for p in h.query("PRICE#")}
    assert "bala" in names  # unmatched receipt lines are never dropped


def test_leftovers_asked_then_kept_or_removed(h):
    a = add(h, "1", {"name": "pão"}, {"name": "leite"}, {"name": "sal"})
    hp.set_checked(h, [{"id": a[0]["id"], "checked": True}])
    need = trips_service.close_trip(h, TODAY, market="Mercadinho")
    assert need["status"] == "needs_leftover_decision" and {u["name"] for u in need["unticked"]} == {"leite", "sal"}
    partial = trips_service.close_trip(h, TODAY, leftovers={a[1]["id"]: "keep"})
    assert partial["status"] == "needs_leftover_decision" and [u["name"] for u in partial["unticked"]] == ["sal"]
    done = trips_service.close_trip(h, TODAY, leftovers={a[1]["id"]: "keep", a[2]["id"]: "remove"}, total_paid=1234)
    assert done["trip"]["total_paid"] == 1234
    assert [i["name"] for i in items_service.live_items(h)] == ["leite"]
    assert trips_service.get_spending(h, "2026-12-01", "2026-12-31")["total_paid"] == 1234


def test_keep_all_and_trip_without_total(h):
    add(h, "1", {"name": "pão"})
    trips_service.close_trip(h, TODAY, keep_all=True)
    sp = trips_service.get_spending(h, "2026-12-01", "2026-12-01")
    assert sp["trips"] == 1 and sp["trips_without_total"] == 1 and sp["total_paid"] == 0
    assert len(items_service.live_items(h)) == 1


def test_delete_trip_forgets_its_receipt_prices_and_spending(h):
    trip = closed_trip(h)
    assert trip["receipt_key"] == "d1" and trip["total_paid"] == 1590
    assert trips_service.delete_trip(h, trip["id"])["deleted"] >= 3  # trip, receipt and the recorded price
    assert trips_service.list_trips(h) == [] and h.get("RECEIPT#d1") is None and h.query("PRICE#") == []
    assert trips_service.get_spending(h, "2000-01-01", "2999-01-01")["trips"] == 0
    assert add(h, "x", {"name": "café", "unit": "pacote"})[0]["effective_price"] is None  # the estimate forgot it
    with pytest.raises(NotFound):
        trips_service.delete_trip(h, trip["id"])


def test_delete_trip_without_receipt_and_missing_receipt_row(h):
    add(h, "t1", {"name": "pão"})
    trips_service.close_trip(h, TODAY, keep_all=True)
    (trip,) = trips_service.list_trips(h)
    assert trips_service.delete_trip(h, trip["id"])["deleted"] >= 1
    closed_trip(h, "d2")
    h.t.delete_item(Key={"PK": h.pk, "SK": "RECEIPT#d2"})  # receipt already gone: still deletes the trip
    assert trips_service.delete_trip(h, trips_service.list_trips(h)[0]["id"])["deleted"] >= 1


def test_forgot_answers_are_saved_and_counted(h):
    closed_trip(h, "f1")
    (trip,) = trips_service.list_trips(h)
    assert trip["forgot"] is None and trips_service.get_spending(h, "2000-01-01", "2999-01-01")["forgot_unanswered"] == 1
    assert trips_service.answer_forgot(h, trip["id"], [], TODAY) == {"forgot": [], "added": []}  # the answer "nothing" is kept
    sp = trips_service.get_spending(h, "2000-01-01", "2999-01-01")
    assert (sp["forgot_nothing"], sp["forgot_something"], sp["forgot_unanswered"]) == (1, 0, 0)
    out = trips_service.answer_forgot(h, trip["id"], [" sal ", "", "óleo"], TODAY)
    assert out == {"forgot": ["sal", "óleo"], "added": ["sal", "óleo"]}
    assert trips_service.answer_forgot(h, trip["id"], ["sal"], TODAY)["added"] == []  # already on the list
    assert sorted(i["name"] for i in items_service.live_items(h)) == ["sal", "óleo"]
    assert trips_service.get_spending(h, "2000-01-01", "2999-01-01")["forgot_something"] == 1
    with pytest.raises(NotFound):
        trips_service.answer_forgot(h, "nope", [], TODAY)


def test_an_unticked_item_on_the_receipt_can_be_answered_not_bought(h):
    items = add(h, "nb1", {"name": "pão"}, {"name": "leite"})
    pao, leite = items[0]["id"], items[1]["id"]
    hp.set_checked(h, [{"id": pao, "checked": True}])
    hp.store_receipt(h, "nb", "photo", [line("PAO", 100), line("LEITE", 500)], 600, TODAY)
    receipts_service.review_receipt(h, "nb", {"PAO": "pão", "LEITE": "leite"})
    assert trips_service.close_trip(h, TODAY, "nb")["unticked_on_receipt"] == [leite]
    assert trips_service.close_trip(h, TODAY, "nb")["status"] == "needs_review"  # still asks until answered
    after = trips_service.close_trip(h, TODAY, "nb", not_bought_item_ids=[leite])  # "not bought": no more mismatch question
    assert after["status"] == "needs_leftover_decision" and [u["id"] for u in after["unticked"]] == [leite]
    done = trips_service.close_trip(h, TODAY, "nb", not_bought_item_ids=[leite], leftovers={leite: "keep"})
    assert done["status"] == "closed" and [i["name"] for i in items_service.live_items(h)] == [
        "leite"
    ]  # leite stays on the list, unticked
