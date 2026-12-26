"""DynamoDB access: the table and the household-scoped view of it. Every operation acts on one household, resolved from
the signed-in `sub`; nothing here accepts a household id from a caller. One record per item, so concurrent edits never
overwrite the whole list. Layout: ADR-004."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key


def plain(v: Any) -> Any:
    """DynamoDB Decimals to plain JSON numbers."""
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def public(row: dict[str, Any]) -> dict[str, Any]:
    """A stored row without its storage keys (they are not part of the API)."""
    return {k: v for k, v in row.items() if k not in ("PK", "SK")}


VERSION = "SPENDING"  # the household's spending change counter (ADR-027); a reset keeps it


class Store:
    def __init__(self, table_name: str, resource: Any = None):
        self.ddb = resource or boto3.resource("dynamodb")
        self.t = self.ddb.Table(table_name)

    @property
    def conditional_failed(self) -> type[Exception]:
        return self.ddb.meta.client.exceptions.ConditionalCheckFailedException

    def household(self, hid: str) -> "Household":
        return Household(self, hid)


class Household:
    def __init__(self, store: Store, hid: str):
        self.s, self.id, self.t, self.pk = store, hid, store.t, f"HOUSEHOLD#{hid}"

    @property
    def conditional_failed(self) -> type[Exception]:
        return self.s.conditional_failed

    def query(self, prefix: str, consistent: bool = False) -> list[dict[str, Any]]:
        cond = Key("PK").eq(self.pk) & Key("SK").begins_with(prefix) if prefix else Key("PK").eq(self.pk)
        kw: dict[str, Any] = {"KeyConditionExpression": cond, "ConsistentRead": consistent}
        rows: list[dict[str, Any]] = []
        while True:
            page = self.t.query(**kw)
            rows += page["Items"]
            if "LastEvaluatedKey" not in page:
                return rows
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def get(self, sk: str) -> dict[str, Any] | None:
        return self.t.get_item(Key={"PK": self.pk, "SK": sk}).get("Item")

    def put(self, sk: str, **attrs: Any) -> dict[str, Any]:
        item = {"PK": self.pk, "SK": sk, **attrs}
        self.t.put_item(Item=item)
        return item

    def delete(self, rows: list[dict[str, Any]]) -> int:
        with self.t.batch_writer() as batch:
            for r in rows:
                batch.delete_item(Key={"PK": r["PK"], "SK": r["SK"]})
        return len(rows)

    def key(self, sk: str) -> dict[str, Any]:
        return {"TableName": self.t.name, "Key": {"PK": self.pk, "SK": sk}}

    def write_spending(self, *ops: dict[str, Any]) -> None:
        """The given transaction steps plus one bump of `spending_version`, all or nothing: no change that matters to
        spending is ever saved without clients being able to notice it."""
        # ponytail: one counter item per household, so two writes at the same instant can cancel one of them (nothing is
        # saved, the caller retries). Add a retry here if that ever shows up in the logs.
        self.s.ddb.meta.client.transact_write_items(TransactItems=[*ops, {"Update": self._bump()}])

    def touch_spending(self) -> None:
        """Bump `spending_version` for a change to the open list or its prices (the forecast, ADR-028). Call it after the
        write: a client that sees the new version then also sees the change."""
        # ponytail: a separate write, so a crash between the two leaves that one change unnoticed until the next bump
        self.t.update_item(**{k: v for k, v in self._bump().items() if k != "TableName"})

    def _bump(self) -> dict[str, Any]:
        return {
            **self.key(VERSION),
            "UpdateExpression": "SET updated_at = :now ADD version :one",
            "ExpressionAttributeValues": {":now": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), ":one": 1},
        }

    def put_op(self, sk: str, **attrs: Any) -> dict[str, Any]:
        return {"Put": {"TableName": self.t.name, "Item": {"PK": self.pk, "SK": sk, **attrs}}}

    def spending_version(self) -> tuple[int, str | None]:
        row = self.t.get_item(Key={"PK": self.pk, "SK": VERSION}, ConsistentRead=True).get("Item")
        return (int(row["version"]), row["updated_at"]) if row else (0, None)
