from fastapi import APIRouter, Depends, Query, Response

from app.core.db import Household
from app.core.dependencies import today
from app.households.dependencies import current_household
from app.households.schemas import DeletedOut
from app.items import service as items_service
from app.items.schemas import ForecastOut
from app.oauth.dependencies import spending_household
from app.trips import service
from app.trips.schemas import (
    CloseIn,
    CloseOut,
    ForgotIn,
    ForgotOut,
    MonthlySpendingOut,
    PaymentIn,
    SpendingOut,
    SpendingRangeOut,
    TripOut,
    TripSummary,
)

router = APIRouter(prefix="/api")
H = Depends(current_household)
connected = APIRouter(prefix="/connected")  # for connected apps only: their own token and scope (ADR-026)
MONTH = r"^[0-9]{4}-(0[1-9]|1[0-2])$"


@router.post("/trips/close", response_model=CloseOut, response_model_exclude_unset=True)
def close_trip(body: CloseIn, h: Household = H):
    return service.close_trip(h, today(), **body.model_dump())


@router.get("/trips", response_model=list[TripSummary])
def list_trips(h: Household = H):
    return service.list_trips(h)


@router.delete("/trips/{trip_id}", response_model=DeletedOut)
def delete_trip(trip_id: str, h: Household = H):
    return service.delete_trip(h, trip_id)


@router.post("/trips/{trip_id}/forgot", response_model=ForgotOut)
def answer_forgot(trip_id: str, body: ForgotIn, h: Household = H):
    return service.answer_forgot(h, trip_id, body.items, today())


@router.put("/trips/{trip_id}/payment", response_model=TripOut, response_model_exclude_unset=True)
def set_payment(trip_id: str, body: PaymentIn, h: Household = H):
    return service.set_trip_payment(h, trip_id, body.paid_credit)


@router.get("/spending", response_model=SpendingOut)
def get_spending(start: str, end: str, h: Household = H):
    return service.get_spending(h, start, end)


@connected.get("/spending/monthly", response_model=MonthlySpendingOut | SpendingRangeOut)
def monthly_spending(
    response: Response,
    month: str | None = Query(None, pattern=MONTH),
    first: str | None = Query(None, alias="from", pattern=MONTH),
    last: str | None = Query(None, alias="to", pattern=MONTH),
    h: Household = Depends(spending_household),
):
    response.headers["Cache-Control"] = "no-store"
    return service.monthly_spending(h, month, first, last)


@connected.get("/spending/forecast", response_model=ForecastOut)
def spending_forecast(response: Response, h: Household = Depends(spending_household)):
    response.headers["Cache-Control"] = "no-store"
    return items_service.forecast(h, today())
