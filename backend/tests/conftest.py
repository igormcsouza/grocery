import os

import boto3
import pytest
from moto import mock_aws

os.environ.update(AWS_DEFAULT_REGION="sa-east-1", AWS_ACCESS_KEY_ID="x", AWS_SECRET_ACCESS_KEY="x", ENV="local", TABLE="grocery")


@pytest.fixture
def table(tmp_path, monkeypatch):
    monkeypatch.setenv("DEV_KEY_PATH", str(tmp_path / "key.pem"))
    from app.core import config as settings
    from app.core import security as auth
    from app.dev import auth as devauth
    from app.households import dependencies as deps
    from app.oauth import dependencies as oauth_deps

    for f in (settings.get_settings, deps.get_store, oauth_deps.get_oauth, devauth._private_key, auth._jwks_client):
        f.cache_clear()
    with mock_aws():
        ddb = boto3.resource("dynamodb")
        ddb.create_table(
            TableName="grocery",
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"}, {"AttributeName": "SK", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield ddb.Table("grocery")


@pytest.fixture
def store(table):
    from app.core.db import Store

    return Store("grocery")


@pytest.fixture
def h(store):
    from app.households import service

    return service.household_for(store, "alex")


@pytest.fixture
def client(table):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(), base_url="http://localhost:8000") as c:
        yield c
