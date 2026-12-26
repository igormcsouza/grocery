from fastapi import APIRouter, Depends

from app.core.db import Household
from app.core.dependencies import today
from app.households.dependencies import current_household
from app.households.schemas import DeletedOut
from app.receipts import service
from app.receipts.schemas import LinesIn, QrIn, ReceiptOut, ReceiptSummary, ReviewIn, ReviewOut

router = APIRouter(prefix="/api/receipts")
H = Depends(current_household)


@router.get("", response_model=list[ReceiptSummary])
def list_receipts(h: Household = H):
    return service.list_receipts(h)


@router.post("/qr", response_model=ReceiptOut, response_model_exclude_unset=True)
def import_receipt_qr(body: QrIn, h: Household = H):
    return service.import_receipt_qr(h, body.url, today())


@router.post("/lines", response_model=ReceiptOut, response_model_exclude_unset=True)
def submit_receipt_lines(body: LinesIn, h: Household = H):
    return service.submit_receipt_lines(h, body.lines, body.total, today(), body.key)


@router.post("/{key}/review", response_model=ReviewOut)
def review_receipt(key: str, body: ReviewIn, h: Household = H):
    return service.review_receipt(h, key, body.alias_map)


@router.delete("/{key}", response_model=DeletedOut)
def delete_receipt(key: str, h: Household = H):
    return service.delete_receipt(h, key)
