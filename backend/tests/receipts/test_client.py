import json

import pytest

from app.core.exceptions import Invalid
from app.receipts import client
from tests.receipts.samples import GOOD, KEY, PAGE


def test_parse_request_accepts_a_bare_key_and_qr_v2_and_v3():
    assert client.parse_request(KEY) == (KEY, {"chave_acesso": KEY, "versao_qrcode": "3", "tipo_ambiente": "1"})
    assert client.parse_request(f"  {KEY}\n")[0] == KEY
    key, body = client.parse_request(GOOD)
    assert key == KEY and body == {
        "chave_acesso": KEY,
        "versao_qrcode": "2",
        "tipo_ambiente": "1",
        "identificador_csc": "1",
        "codigo_hash": "ABC",
    }
    assert client.parse_request(GOOD.replace("|2|1|1|ABC", "%7C3%7C1"))[1]["versao_qrcode"] == "3"
    assert client.parse_request(GOOD.replace("http", "https", 1))[0] == KEY


def test_parse_request_contingency_v2_needs_its_extra_fields():
    ckey = KEY[:34] + "9" + KEY[35:]
    url = f"http://nfce.sefaz.ce.gov.br/pages/ShowNFCe.html?p={ckey}|2|1|20261130|4200|DIG|1|HASH"
    assert client.parse_request(url)[1]["valor_total_nfce"] == "4200"
    with pytest.raises(Invalid):
        client.parse_request(url.replace("|HASH", ""))


def test_parse_request_rejects_everything_else():
    page = "https://nfce.sefaz.ce.gov.br/pages/ShowNFCe.html?p="
    for bad in (
        "https://evil.example/pages/ShowNFCe.html?p=" + KEY + "|3|1",
        "https://nfce.sefaz.ce.gov.br.evil.example/pages/ShowNFCe.html?p=" + KEY + "|3|1",
        "https://nfce.sefaz.ce.gov.br/other?p=" + KEY + "|3|1",
        "https://nfce.sefaz.ce.gov.br:8443/pages/ShowNFCe.html?p=" + KEY + "|3|1",
        "ftp://nfce.sefaz.ce.gov.br/pages/ShowNFCe.html?p=" + KEY + "|3|1",
        page + "123|3|1",
        page,
        page + KEY,  # no version
        page + KEY + "|9|1",  # unknown version
        page + KEY + "|3|2",  # homologation environment
        page + KEY + "|2|1|1",  # v2 without its hash
        "12345",
        "",
    ):
        with pytest.raises(Invalid):
            client.parse_request(bad)


def test_rate_limit():
    client._calls.clear()
    for _ in range(client.RATE_PER_MINUTE):
        client._rate_limit(1000.0)
    with pytest.raises(Invalid):
        client._rate_limit(1001.0)
    client._rate_limit(1100.0)  # a minute later it is allowed again
    client._calls.clear()


class FakeOpener:
    def __init__(self, steps):
        self.steps, self.requests = list(steps), []

    def open(self, req, timeout):
        self.requests.append(req)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class Resp:
    def __init__(self, body):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        return self.body[:n]


def http_error(code):
    import email.message
    import urllib.error

    return urllib.error.HTTPError("http://x", code, "x", email.message.Message(), None)


def patch_opener(monkeypatch, steps):
    client._calls.clear()
    opener = FakeOpener(steps)
    monkeypatch.setattr(client.urllib.request, "build_opener", lambda *a: opener)
    return opener


def test_fetch_posts_the_key_to_the_exact_api_and_returns_the_fragment(monkeypatch):
    opener = patch_opener(monkeypatch, [Resp({"xml": PAGE})])
    assert "LEITE" in client.fetch(KEY)
    req = opener.requests[0]
    assert req.full_url == "http://nfce.sefaz.ce.gov.br/nfce/api/notasFiscal/qrcodev3/" and req.get_method() == "POST"
    assert json.loads(req.data) == {"chave_acesso": KEY, "versao_qrcode": "3", "tipo_ambiente": "1"}
    patch_opener(monkeypatch, [Resp({"xml": PAGE})])
    client.fetch(GOOD)  # a v2 QR address goes to the v2 endpoint


def test_fetch_reports_service_errors(monkeypatch):
    import urllib.error

    cases = [
        (Resp({"erro": "236 - Regra de neg&oacute;cios <b>da</b> NFC-e"}), "236 - Regra de negócios da NFC-e"),
        (Resp(b"<html>not json"), "unexpected"),
        (Resp({"nothing": 1}), "unexpected"),
        (Resp([1, 2]), "unexpected"),
        (Resp(b"x" * (client.MAX_BYTES + 5)), "large"),
        (http_error(503), "503"),
        (http_error(302), "302"),  # redirects are never followed
        (urllib.error.URLError("down"), "reached"),
    ]
    for step, message in cases:
        patch_opener(monkeypatch, [step])
        with pytest.raises(Invalid, match=message):
            client.fetch(KEY)


def test_fetch_refuses_bad_input_before_any_request(monkeypatch):
    opener = patch_opener(monkeypatch, [])
    with pytest.raises(Invalid):
        client.fetch("https://evil.example/x")
    assert opener.requests == []


def test_no_redirect_handler_returns_none():
    assert client._NoRedirect().redirect_request() is None
