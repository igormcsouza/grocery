from fastapi.testclient import TestClient

from app.dev import auth as devauth


def test_dev_key_is_reused_from_disk(table):
    first = devauth.public_key().public_numbers()
    devauth._private_key.cache_clear()
    assert devauth.public_key().public_numbers() == first


def test_local_table_is_created_once(monkeypatch):
    import boto3
    from moto import mock_aws

    from app.dev import localdb

    with mock_aws():
        localdb.ensure_table("fresh")
        localdb.ensure_table("fresh")  # already there: nothing to do
        assert boto3.client("dynamodb").describe_table(TableName="fresh")["Table"]["KeySchema"][0]["AttributeName"] == "PK"


def test_compose_startup_creates_the_table_and_healthz_answers(monkeypatch):
    from app.core import config as settings
    from app.dev import localdb
    from app.main import create_app

    created = []
    monkeypatch.setattr(localdb, "ensure_table", created.append)
    monkeypatch.setenv("AWS_ENDPOINT_URL", "http://aws:5000")
    monkeypatch.setenv("TABLE", "bootstrapped")
    settings.get_settings.cache_clear()
    with TestClient(create_app()) as c:
        assert c.get("/healthz").json() == {"status": "ok"}
    assert created == ["bootstrapped"]
    settings.get_settings.cache_clear()
