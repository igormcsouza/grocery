"""Emission date and payment rows (ADR-027). The layout follows the national NFC-e page; the sample is synthetic."""

import pytest

from app.receipts import parser
from tests.receipts.samples import PAGE, with_payment


def test_a_page_without_date_or_payment_reads_as_unknown():
    r = parser.parse(PAGE)
    assert r["purchased_on"] is None and r["paid_credit"] is None


@pytest.mark.parametrize(
    "rows, credit",
    [
        ([("Dinheiro", "17,48")], 0),
        ([("Cartão de Débito", "17,48")], 0),
        ([("PIX", "17,48")], 0),
        ([("Pagamento Instantâneo (PIX) - Dinâmico", "17,48")], 0),
        ([("Cartão de Crédito", "17,48")], 1748),
        ([("Cartão de Crédito", "10,00"), ("Dinheiro", "10,00"), ("Troco ", "2,52")], 1000),
        ([("Cartao de Credito", "30,00")], 1748),  # never more than the total
        ([("Vale Alimentação", "17,48")], 0),  # only two buckets: whatever is not a credit card is cash
        ([("Crédito Loja", "17,48")], 0),
        ([("Cartão de Crédito", "10,00"), ("Outros", "7,48")], 1000),
        ([("Cartão de Crédito", "10,00")], None),  # a payment row is missing
        ([("Dinheiro", "??")], None),
        ([("Troco", "0,00")], None),
    ],
)
def test_payment_split(rows, credit):
    r = parser.parse(with_payment(rows))
    assert r["paid_credit"] == credit
    assert r["total"] == 1748 and len(r["lines"]) == 2


@pytest.mark.parametrize(
    "info, day",
    [
        (
            "<li><strong>Número: </strong>12 <strong>Emissão: </strong>30/11/2026 23:58:11-03:00 - Via Consumidor</li>",
            "2026-11-30",
        ),
        ("<li>EMISSÃO NORMAL Protocolo de Autorização: 123 01/12/2026</li>", None),
        ("<li><strong>Emissão: </strong>31/02/2026 10:00:00</li>", None),
    ],
)
def test_emission_date(info, day):
    assert parser.parse(PAGE.replace("</body>", f"<ul>{info}</ul></body>"))["purchased_on"] == day
