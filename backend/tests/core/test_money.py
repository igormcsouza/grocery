from decimal import Decimal

from app.core.money import line_total


def test_line_total_rounds_half_up():
    assert line_total(Decimal("0.5"), 399) == 200  # 199.5
    assert line_total(Decimal("1.25"), 1000) == 1250
