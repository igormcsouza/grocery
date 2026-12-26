"""Monthly spending for connected apps, purchase dates, the payment split and `spending_version` (ADR-027)."""

from datetime import date

import pytest

from app.core.exceptions import Invalid, NotFound
from app.households import service as households
from app.receipts import client as sefaz
from app.receipts import service as receipts_service
from app.trips import service as trips_service
from tests import helpers as hp
from tests.helpers import TODAY, add, closed_trip, line
from tests.receipts.samples import GOOD, KEY, with_payment


def version(h):
    return h.spending_version()[0]


def month(h, m):
    return trips_service.monthly_spending(h, m, None, None)


def imported(h, monkeypatch, rows, issued="30/11/2026 21:00:00-03:00"):
    monkeypatch.setattr(sefaz, "fetch", lambda _: with_payment(rows, issued))
    return receipts_service.import_receipt_qr(h, GOOD, TODAY)


def test_the_month_is_the_purchase_date_from_the_receipt(h, monkeypatch):
    r = imported(h, monkeypatch, [("Cartão de Crédito", "7,48"), ("PIX", "10,00")])
    assert (r["purchased_on"], r["paid_credit"]) == ("2026-11-30", 748)
    out = trips_service.close_trip(h, TODAY, KEY)  # closed on Dec 1
    assert "ask_payment" not in out
    assert (out["trip"]["purchased_on"], out["trip"]["paid_cash"], out["trip"]["paid_credit"]) == ("2026-11-30", 1000, 748)
    nov = month(h, "2026-11")
    assert nov == nov | {
        "month": "2026-11", "total_paid": 1748, "paid_cash": 1000, "paid_credit": 748, "trips": 1,
        "trips_without_total": 0, "last_purchase_on": "2026-11-30",
    }  # fmt: skip
    assert month(h, "2026-12") == month(h, "2026-12") | {"trips": 0, "total_paid": 0, "last_purchase_on": None}
    assert trips_service.get_spending(h, "2026-11-01", "2026-11-30")["total_paid"] == 1748  # the MCP agrees
    assert trips_service.list_trips(h)[0]["purchased_on"] == "2026-11-30"


def test_a_receipt_dated_in_the_future_falls_back_to_the_closing_day(h, monkeypatch):
    assert imported(h, monkeypatch, [("PIX", "17,48")], "02/12/2026 10:00:00")["purchased_on"] is None
    trip = trips_service.close_trip(h, TODAY, KEY)["trip"]
    assert trip["purchased_on"] == "2026-12-01"


def test_without_a_receipt_payment_is_asked_and_counts_as_cash_until_answered(h):
    out = trips_service.close_trip(h, TODAY, total_paid=5000)
    assert out["ask_payment"] == "Como pagou? Débito/Pix ou crédito?"
    trip = out["trip"]
    assert (trip["purchased_on"], trip["paid_cash"], trip["paid_credit"]) == ("2026-12-01", 5000, 0)
    before = version(h)
    split = trips_service.set_trip_payment(h, trip["id"], 1500)
    assert (split["paid_cash"], split["paid_credit"]) == (3500, 1500)
    assert version(h) == before + 1
    assert month(h, "2026-12") == month(h, "2026-12") | {"total_paid": 5000, "paid_cash": 3500, "paid_credit": 1500}
    for bad in (-1, 5001, True):
        with pytest.raises(Invalid):
            trips_service.set_trip_payment(h, trip["id"], bad)
    with pytest.raises(NotFound):
        trips_service.set_trip_payment(h, "nope", 0)
    assert version(h) == before + 1


def test_payment_given_when_closing_is_not_asked_again(h):
    out = trips_service.close_trip(h, TODAY, total_paid=900, paid_credit=900)
    assert "ask_payment" not in out and (out["trip"]["paid_cash"], out["trip"]["paid_credit"]) == (0, 900)


@pytest.mark.parametrize("args", [{"paid_credit": 10}, {"total_paid": 5, "paid_credit": 10}, {"total_paid": -5}])
def test_a_bad_split_changes_nothing(h, args):
    items = add(h, "1", {"name": "pão"})
    before = version(h)
    with pytest.raises(Invalid):
        trips_service.close_trip(h, TODAY, bought_item_ids=[items[0]["id"]], keep_all=True, **args)
    assert trips_service.list_trips(h) == [] and version(h) == before
    assert h.get(f"ITEM#{items[0]['id']}")["checked"] is False


def test_a_total_typed_lower_than_the_receipts_credit_part_never_goes_negative(h, monkeypatch):
    imported(h, monkeypatch, [("Cartão de Crédito", "17,48")])
    trip = trips_service.close_trip(h, TODAY, KEY, total_paid=1000)["trip"]
    assert (trip["paid_cash"], trip["paid_credit"]) == (0, 1000)


def test_trips_without_a_total(h):
    out = trips_service.close_trip(h, TODAY)
    assert "ask_payment" not in out
    assert month(h, "2026-12") == month(h, "2026-12") | {"trips": 1, "trips_without_total": 1, "total_paid": 0, "paid_cash": 0}
    with pytest.raises(Invalid):
        trips_service.set_trip_payment(h, out["trip"]["id"], 0)


def test_trips_closed_before_this_change_read_as_cash_on_the_closing_day(h):
    h.put("TRIP#old", id="old", status="closed", closed_at="2026-10-31", estimate=0, total_paid=1234, items=[])
    assert month(h, "2026-10") == month(h, "2026-10") | {
        "total_paid": 1234, "paid_cash": 1234, "paid_credit": 0, "last_purchase_on": "2026-10-31",
        "spending_version": 0, "updated_at": None,
    }  # fmt: skip
    assert trips_service.list_trips(h)[0]["purchased_on"] == "2026-10-31"
    assert "purchased_on" not in h.get("TRIP#old")  # read fallback: nothing is rewritten


def test_every_change_bumps_the_version(h):
    receipts_service.submit_receipt_lines(h, [], None, TODAY, key="p1")
    assert version(h) == 1
    receipts_service.submit_receipt_lines(h, [], None, TODAY, key="p1")  # a duplicate changes nothing
    assert version(h) == 1
    assert receipts_service.delete_receipt(h, "p1") == {"deleted": 1} and version(h) == 2
    trip = closed_trip(h)  # import (3) + close (4)
    assert version(h) == 4
    assert trips_service.close_trip(h, TODAY, "d1")["duplicate"] is True and version(h) == 4
    trips_service.delete_trip(h, trip["id"])
    assert version(h) == 5
    assert month(h, "2026-11")["total_paid"] == 0  # recomputed, never cached
    households.reset_household(h, "APAGAR TUDO")
    assert version(h) == 6 and h.spending_version()[1].endswith("Z")


def test_ranges(h):
    closed_trip(h, "a", "2026-11-20")
    hp.receipt(h, "b", [line("café", 1000)], "2027-01-05")
    out = trips_service.monthly_spending(h, None, "2026-11", "2027-01")
    assert [(m["month"], m["total_paid"]) for m in out["months"]] == [("2026-11", 1590), ("2026-12", 0), ("2027-01", 1000)]
    assert (out["from"], out["to"], out["spending_version"]) == ("2026-11", "2027-01", version(h))
    assert len(trips_service.monthly_spending(h, None, "2024-01", "2026-12")["months"]) == 36
    assert date.fromisoformat(out["months"][0]["last_purchase_on"]) == date(2026, 11, 20)
