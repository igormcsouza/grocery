"""Parses the receipt page fragment (NFC-e item rows) into lines, total, emission date and how much went on a credit card.
Only those leave this module. The emission date (`dhEmi`) and payment (`tPag`) rows follow the national NFC-e page layout
and are NOT verified against a real receipt: anything not understood comes back as None, never as a guess."""

import re
from datetime import date
from html.parser import HTMLParser
from typing import Any

from app.core.exceptions import Invalid


def _centavos(text: str) -> int:
    m = re.search(r"\d[\d.]*,\d{1,4}|\d+", text)
    if not m:
        raise Invalid("receipt amount not found")
    reais, _, cents = m.group(0).replace(".", "").partition(",")
    return int(reais) * 100 + int((cents + "00")[:2])


def _decimal(text: str) -> str:
    m = re.search(r"\d[\d.]*,\d+|\d+", text)
    if not m:
        raise Invalid("receipt quantity not found")
    return m.group(0).replace(".", "").replace(",", ".")


_ISSUED = re.compile(r"Emiss[ãa]o\s*:\s*(\d{2})/(\d{2})/(\d{4})", re.IGNORECASE)
_CREDIT = re.compile(r"cart[ãa]o\s+(de\s+)?cr[ée]dito")


def _issued_on(text: str) -> str | None:
    m = _ISSUED.search(text)
    if not m:
        return None
    day, month, year = (int(g) for g in m.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _paid_credit(payments: list[tuple[str, str]], total: int) -> int | None:
    """Centavos paid by credit card; every other method counts as cash. None when the payment rows can't be read: none
    found, a garbled amount, or amounts that don't cover the total. Change ("troco") only comes out of cash, so the
    credit part is taken as it is."""
    credit = covered = 0
    for method, amount in payments:
        name = method.strip().lower()
        if name.startswith("troco"):
            continue
        try:
            value = _centavos(amount)
        except Invalid:
            return None
        covered += value
        credit += value if _CREDIT.search(name) else 0
    return min(credit, total) if covered and covered >= total - 1 else None


class _Rows(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict[str, str]] = []
        self.total = ""
        self.text: list[str] = []
        self.payments: list[tuple[str, str]] = []  # (method, amount) as printed
        self._method = ""
        self._in_method = False
        self._row: dict[str, str] | None = None
        self._cls: str | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        if tag == "tr" and str(a.get("id", "")).lower().startswith("item"):
            self._row = {}
        if tag == "label" and "tx" in (a.get("class") or "").split():  # a payment row: its label names the method
            self._method, self._in_method = "", True
        if tag == "span":  # nested tags (<strong> labels) keep the span's class
            cls = (a.get("class") or "").split()
            if "totalNumb" in cls:  # several spans share it (item count, payments, taxes): the amount to pay is txtMax
                self._cls = "totalNumb" if "txtMax" in cls else "payment" if self._method else None
            else:
                self._cls = next((c for c in cls if c in ("txtTit", "RCod", "Rqtd", "RUN", "RvlUnit", "valor")), None)

    def handle_endtag(self, tag: str) -> None:
        if tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        if tag == "label":
            self._in_method = False
        if tag == "span":
            self._cls = None

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self._in_method:
            self._method += data
        elif self._cls == "payment" and data.strip():
            self.payments.append((self._method, data))
            self._method, self._cls = "", None
        elif self._cls == "totalNumb" and not self.total:
            self.total = data
        elif self._row is not None and self._cls and data.strip():
            self._row[self._cls] = self._row.get(self._cls, "") + " " + data.strip()


def parse(html: str) -> dict[str, Any]:
    p = _Rows()
    p.feed(html)
    if not p.rows or not p.total:
        raise Invalid("receipt page has no items; the layout may have changed")
    lines = []
    for r in p.rows:
        code = re.search(r"C[oó]digo:\s*([^)\s]+)", r.get("RCod", ""))
        qty = _decimal(r.get("Rqtd", "").replace("Qtd.:", ""))
        lines.append(
            {
                "code": code.group(1) if code else None,
                "description": r.get("txtTit", "").strip(),
                "quantity": qty,
                "unit": re.sub(r"UN:", "", r.get("RUN", "")).strip().lower() or "un",
                "unit_price": _centavos(r.get("RvlUnit", "").replace("Vl. Unit.:", "")),
                "total": _centavos(r.get("valor", "")),
            }
        )
    total = _centavos(p.total)
    return {
        "lines": lines,
        "total": total,
        "purchased_on": _issued_on(" ".join(p.text)),
        "paid_credit": _paid_credit(p.payments, total),
    }
