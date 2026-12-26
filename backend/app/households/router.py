from fastapi import APIRouter, Depends

from app.core.db import Household, Store
from app.core.security import current_user
from app.households import service
from app.households.dependencies import current_household, get_store
from app.households.schemas import DeletedOut, HouseholdOut, InviteOut, JoinIn, JoinOut, ResetIn

router = APIRouter(prefix="/api/household")


@router.get("", response_model=HouseholdOut)
def household(h: Household = Depends(current_household)):
    return {"members": service.member_count(h)}


@router.post("/invite", response_model=InviteOut)
def invite(h: Household = Depends(current_household)):
    return {"code": service.invite(h)}


@router.post("/join", response_model=JoinOut)
def join(body: JoinIn, sub: str = Depends(current_user), store: Store = Depends(get_store)):
    return {"household": service.join(store, sub, body.code).id}


@router.post("/reset", response_model=DeletedOut)
def reset_household(body: ResetIn, h: Household = Depends(current_household)):
    return service.reset_household(h, body.confirm)
