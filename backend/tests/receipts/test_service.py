from datetime import date

import pytest

from app.core.exceptions import Conflict, NotFound
from app.households import service as households_service
from app.receipts import service as receipts_service
from app.trips import service as trips_service
from tests import helpers as hp
from tests.helpers import TODAY, closed_trip, line


def test_receipt_import_twice_changes_nothing(h):
    first = hp.store_receipt(h, "k", "qr", [line("PAO FRANCES", 100)], 100, TODAY)
    again = hp.store_receipt(h, "k", "qr", [line("OUTRA COISA", 999)], 999, TODAY)
    assert again["duplicate"] is True and again["lines"] == first["lines"]


def test_receipt_warnings_flag_bad_totals(h):
    bad = line("x", 100)
    bad["total"] = 150
    r = hp.store_receipt(h, "w", "photo", [bad], 999, TODAY)
    assert len(r["warnings"]) == 2


def test_receipt_not_found(h):
    for call in (lambda: receipts_service.review_receipt(h, "none"), lambda: trips_service.close_trip(h, TODAY, "none")):
        with pytest.raises(NotFound):
            call()


def test_delete_receipt_only_when_unused(h):
    hp.store_receipt(h, "r1", "photo", [line("pão", 100)], 100, TODAY)
    assert receipts_service.delete_receipt(h, "r1") == {"deleted": 1}
    with pytest.raises(NotFound):
        receipts_service.delete_receipt(h, "r1")
    closed_trip(h, "r2")
    with pytest.raises(Conflict):
        receipts_service.delete_receipt(h, "r2")


def test_pending_receipts_are_listed_until_a_trip_uses_them(h):
    hp.store_receipt(h, "r1", "qr", [line("pão", 100)], 100, date(2026, 11, 1))
    hp.store_receipt(h, "r2", "photo", [line("sal", 50), line("óleo", 900)], 950, date(2026, 11, 20))
    out = receipts_service.list_receipts(h)
    assert [r["key"] for r in out] == ["r2", "r1"] and out[0] == {
        "key": "r2",
        "date": "2026-11-20",
        "total": 950,
        "lines": 2,
        "source": "photo",
        "warnings": [],
    }
    trips_service.close_trip(h, TODAY, "r1", keep_all=True)
    assert [r["key"] for r in receipts_service.list_receipts(h)] == ["r2"]


def test_submit_lines_key_is_content_hash(table, store):
    h = households_service.household_for(store, "alex")
    from datetime import date

    line = [{"description": "A", "quantity": "1", "unit": "UN", "unit_price": 100, "total": 100}]
    a = hp.submit_receipt_lines(h, line, 100, date(2026, 12, 1))
    b = hp.submit_receipt_lines(h, line, 100, date(2026, 12, 1))
    assert a["key"] == b["key"] and b["duplicate"] is True
