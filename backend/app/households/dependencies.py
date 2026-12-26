"""The one household-scoped dependency: the household always comes from the token's `sub`, never from the caller.
Lazily built singletons, so importing the app never touches AWS."""

from functools import lru_cache

from fastapi import Depends

from app.core.config import get_settings
from app.core.db import Household, Store
from app.core.security import current_user
from app.households import service


@lru_cache
def get_store() -> Store:
    return Store(get_settings().table)


def household_of(sub: str, store: Store | None = None) -> Household:
    return service.household_for(store or get_store(), sub)


def current_household(sub: str = Depends(current_user)) -> Household:
    return household_of(sub)
