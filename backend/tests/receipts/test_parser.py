import pytest

from app.core.exceptions import Invalid
from app.receipts import parser
from tests.receipts.samples import PAGE


def test_parse_items_and_total():
    r = parser.parse(PAGE)
    assert r["total"] == 1748
    assert r["lines"][0] == {
        "code": "7891234",
        "description": "LEITE INTEGRAL 1L",
        "quantity": "2.0000",
        "unit": "un",
        "unit_price": 499,
        "total": 998,
    }
    assert r["lines"][1]["quantity"] == "1.2500" and r["lines"][1]["unit"] == "kg" and r["lines"][1]["total"] == 750


def test_parse_rejects_changed_layout():
    with pytest.raises(Invalid):
        parser.parse("<html>captcha</html>")


def test_amount_helpers_reject_garbage():
    with pytest.raises(Invalid):
        parser._centavos("abc")
    with pytest.raises(Invalid):
        parser._decimal("abc")
    assert parser._centavos("1.234,5") == 123450
