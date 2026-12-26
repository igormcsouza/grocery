import json
import logging

from app.core.logging import JsonFormatter, request_id


def lines(capsys):
    return [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]


def request_logs(capsys):
    return [x for x in lines(capsys) if x["logger"] == "app.request"]


def test_each_request_is_one_json_line_with_a_request_id(capsys, client):
    r = client.get("/healthz")
    (line,) = request_logs(capsys)
    assert line["method"] == "GET" and line["path"] == "/healthz" and line["status"] == 200
    assert line["request_id"] == r.headers["x-request-id"] and line["duration_ms"] >= 0
    assert request_id.get() is None  # nothing leaks past the request


def test_a_well_formed_incoming_request_id_is_kept_and_a_bad_one_replaced(capsys, client):
    assert client.get("/healthz", headers={"X-Request-ID": "abc-12345678"}).headers["x-request-id"] == "abc-12345678"
    bad = client.get("/healthz", headers={"X-Request-ID": "x y\n"}).headers["x-request-id"]
    assert bad != "x y\n" and len(bad) == 32
    capsys.readouterr()


def test_logs_carry_the_route_not_the_ids_or_secrets_in_the_url(capsys, client):
    client.get("/api/mcp/pending/SECRETID?code=SECRETCODE")
    out = json.dumps(request_logs(capsys))  # our own lines (the HTTP test client logs its URLs too)
    assert "SECRETID" not in out and "SECRETCODE" not in out
    assert "/api/mcp/pending/{pending_id}" in out


def test_exceptions_are_logged_as_a_field():
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.getLogger("t").makeRecord("t", logging.ERROR, __file__, 1, "failed", (), __import__("sys").exc_info())
    out = json.loads(JsonFormatter().format(record))
    assert out["level"] == "ERROR" and out["message"] == "failed" and "ValueError: boom" in out["exception"]
