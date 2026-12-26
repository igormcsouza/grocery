import pytest

from app.core.exceptions import Conflict, Invalid, NotFound
from app.households import service as households_service
from app.items import service as items_service
from app.trips import service as trips_service
from tests import helpers as hp
from tests.helpers import TODAY, add, closed_trip


def test_households_are_isolated(store):
    a, b = households_service.household_for(store, "alice"), households_service.household_for(store, "bob")
    add(a, "1", {"name": "café"})
    assert items_service.get_list(b, TODAY)["sections"] == []
    assert a.id != b.id and households_service.household_for(store, "alice").id == a.id
    item_id = items_service.live_items(a)[0]["id"]
    with pytest.raises(NotFound):
        hp.update_items(b, [{"id": item_id, "quantity": 5}], TODAY)
    assert hp.set_checked(b, [{"id": item_id, "checked": True}])[0]["status"] == "conflict"


def test_invite_and_join(store):
    owner, other = households_service.household_for(store, "alice"), households_service.household_for(store, "bob")
    code = households_service.invite(owner)
    assert households_service.join(store, "bob", code).id == owner.id
    assert households_service.household_for(store, "bob").id == owner.id
    assert households_service.join(store, "bob", code).id == owner.id  # idempotent
    with pytest.raises(NotFound):
        households_service.join(store, "bob", "nope")
    add(other, "1", {"name": "x"})  # now `other` object is stale but data stays in the old household
    c = households_service.household_for(store, "cris")
    add(c, "1", {"name": "y"})
    with pytest.raises(Conflict):
        households_service.join(store, "cris", code)


def test_reset_needs_the_exact_phrase_and_keeps_members(store):
    a, b = households_service.household_for(store, "alice"), households_service.household_for(store, "bob")
    closed_trip(a, "z1")
    add(a, "1", {"name": "pão"})
    add(b, "1", {"name": "chá"})
    for wrong in ("", "apagar tudo", "yes"):
        with pytest.raises(Invalid):
            households_service.reset_household(a, wrong)
    assert items_service.get_list(a, TODAY)["sections"]  # nothing happened
    assert households_service.reset_household(a, "APAGAR TUDO")["deleted"] > 3
    assert items_service.get_list(a, TODAY)["sections"] == [] and trips_service.list_trips(a) == [] and a.query("PRICE#") == []
    assert a.get("MEMBER#alice")["role"] == "owner" and households_service.household_for(store, "alice").id == a.id
    assert items_service.get_list(b, TODAY)["sections"]  # another household is untouched


def test_member_count_follows_invites(store):
    owner = households_service.household_for(store, "alice")
    assert households_service.member_count(owner) == 1
    households_service.join(store, "bob", households_service.invite(owner))
    assert households_service.member_count(owner) == 2
