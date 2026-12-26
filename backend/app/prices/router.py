from fastapi import APIRouter, Depends

from app.core.db import Household
from app.core.dependencies import today
from app.households.dependencies import current_household
from app.prices import service
from app.prices.schemas import QuoteIn, QuoteOut

router = APIRouter(prefix="/api")


@router.post("/prices/quote", response_model=QuoteOut)
def save_price_quote(body: QuoteIn, h: Household = Depends(current_household)):
    return service.save_price_quote(h, body.name, body.unit, body.unit_price, body.source_url, today(), body.market)
