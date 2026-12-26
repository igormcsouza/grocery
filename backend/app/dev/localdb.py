"""Local development only: make sure the emulated DynamoDB has the table the app expects."""

import boto3
from botocore.exceptions import ClientError


def ensure_table(name: str) -> None:
    ddb = boto3.resource("dynamodb")
    try:
        ddb.Table(name).load()
    except ClientError:
        ddb.create_table(
            TableName=name,
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"}, {"AttributeName": "SK", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
