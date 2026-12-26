"""Web API for the list: thin wrappers over the service, always for the caller's own household."""

from fastapi import APIRouter, Depends

from app.core.db import Household
from app.core.dependencies import today
from app.households.dependencies import current_household
from app.items import service
from app.items.schemas import AddIn, CheckIn, CheckResult, IdsIn, ItemOut, ListOut, OpIn, OrderIn, UpdateIn

router = APIRouter(prefix="/api")
H = Depends(current_household)
SENT = {"response_model_exclude_unset": True}  # answers carry only the facts that apply (an add may answer `already_listed`)


@router.get("/list", response_model=ListOut)
def get_list(h: Household = H):
    return service.get_list(h, today())


@router.post("/items", response_model=list[ItemOut], **SENT)
def add_items(body: AddIn, h: Household = H):
    return service.add_items(h, body.operation_id, body.items, today())


@router.patch("/items", response_model=list[ItemOut], **SENT)
def update_items(body: UpdateIn, h: Household = H):
    return service.update_items(h, body.updates, today())


@router.post("/items/remove", response_model=list[str])
def remove_items(body: IdsIn, h: Household = H):
    return service.remove_items(h, body.ids)


@router.post("/items/check", response_model=list[CheckResult], **SENT)
def set_checked(body: CheckIn, h: Household = H):
    return service.set_checked(h, body.changes)


@router.post("/suggestions/{product_id}/confirm", response_model=list[ItemOut], **SENT)
def confirm_suggestion(product_id: str, body: OpIn, h: Household = H):
    return service.confirm_suggestion(h, product_id, body.operation_id, today())


@router.post("/suggestions/{product_id}/dismiss", status_code=204)
def dismiss_suggestion(product_id: str, h: Household = H):
    service.dismiss_suggestion(h, product_id, today())


@router.get("/sections", response_model=list[str])
def get_sections(h: Household = H):
    return service.section_order(h)


@router.put("/sections", response_model=list[str])
def set_sections(body: OrderIn, h: Household = H):
    return service.set_section_order(h, body.order)
