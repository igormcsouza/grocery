from datetime import date

from app.items.suggestions import suggest
from tests.helpers import TODAY


def weekly(n, start=date(2026, 10, 1), step=7):
    return [date.fromordinal(start.toordinal() + step * i).isoformat() for i in range(n)]


def test_suggest_rules():
    due = weekly(4)  # last 2026-10-22, 40 days ago: due
    assert suggest(due, TODAY)["purchases"] == 4
    assert suggest(weekly(3), TODAY) is None  # too little history
    assert suggest(weekly(4, date(2026, 11, 20)), TODAY) is None  # not due yet
    irregular = ["2026-08-01", "2026-08-04", "2026-09-20", "2026-09-22", "2026-10-30"]
    assert suggest(irregular, date(2027, 3, 1)) is None  # irregular intervals
    assert suggest(due + due[-1:], TODAY)["purchases"] == 4  # same day twice counts once


def test_suggest_dismissal_until_next_purchase():
    due = weekly(4)
    assert suggest(due, TODAY, dismissed_at="2026-11-01") is None
    assert suggest([*due, "2026-11-05"], date(2027, 1, 20), dismissed_at="2026-11-01") is not None
